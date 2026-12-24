from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types
from PIL import Image

from src.config import GEMINI_IMAGE_MODEL, get_runtime_api_key, get_runtime_model
from src.models import ShortScriptPlan

_SYSTEM_SCRIPT_PROMPT = """You are a viral short-form video writer and 3D animation director.
Your specialty is funny, punchy, relatable storytelling Shorts (20–45 seconds) inspired by stylized low-poly/cartoon 3D animated Shorts.

Rules:
- When language is "ar-levantine": write ALL spoken narration, hook_banner, and platform captions in natural, witty **Levantine Arabic** (Syrian/Lebanese/Jordanian spoken dialect — funny, conversational, NOT stiff formal MSA).
- When language is "en": write spoken narration, hook_banner, and captions in punchy conversational English.
- Always design fresh, memorable **per-short characters** (1–2 characters max) fitting the joke/story.
- Every character MUST have:
  - A crisp English `visual_description` (stylized 3D cartoon/low-poly look, clear silhouette, simple expressive face, distinct outfit colors).
  - A ready-to-paste `nano_banana_prompt` for generating a clean character reference sheet on a plain neutral background.
- Break the Short into **3 to 6 scenes** (each 4–8 seconds).
- Every `flow_prompt` MUST be in English, explicitly describe **9:16 vertical stylized 3D cartoon animation**, repeat the character's key visual traits so Google Flow (Veo) stays consistent, describe camera movement and comedic action, and end with "no on-screen text, no subtitles, no watermarks".
- `hook_banner` MUST be ultra-short (2–4 words) so it fits cleanly at the top in huge bold text.
- Platform copy should be tailored separately for YouTube Shorts, Instagram Reels, Facebook Reels, and TikTok.
"""


def _get_client(api_key: str | None = None) -> genai.Client:
    key = (api_key or get_runtime_api_key()).strip()
    if not key or key == "your_gemini_api_key_here":
        raise RuntimeError(
            "Missing GEMINI_API_KEY. Paste your free Gemini API key in the sidebar or inside `.env`."
        )
    return genai.Client(api_key=key)


def classify_intent(user_message: str, has_active_plan: bool, api_key: str | None = None) -> str:
    """Classify user message into 'create', 'revise', or 'chat'."""
    lower = user_message.lower().strip()
    # Fast heuristic fallback for obvious commands
    create_keywords = (
        "create",
        "make a short",
        "new short",
        "generate",
        "اعمل",
        "سوي",
        "اعملي",
        "شورت",
        "فيديو",
        "قصة",
    )
    revise_keywords = (
        "revise",
        "change",
        "edit",
        "make it funnier",
        "shorter",
        "longer",
        "hook",
        "عدل",
        "غير",
        "خليه",
        "أضحك",
        "اقصر",
        "اطول",
        "الهوك",
    )
    if has_active_plan and any(k in lower for k in revise_keywords):
        return "revise"
    if any(k in lower for k in create_keywords):
        return "create"

    client = _get_client(api_key)
    prompt = (
        f"Classify this message for a Shorts creation chatbot into exactly one word: "
        f"'create' (wants a new Short script), 'revise' (wants edits to the current Short plan), "
        f"or 'chat' (general question or brainstorming).\n"
        f"Has active plan: {has_active_plan}\n"
        f"User message: {user_message}\n"
        f"Answer with only one word:"
    )
    resp = client.models.generate_content(model=get_runtime_model(), contents=prompt)
    answer = (resp.text or "chat").strip().lower()
    if "revise" in answer and has_active_plan:
        return "revise"
    if "create" in answer:
        return "create"
    return "chat"


def chat_reply(
    user_message: str,
    history: list[dict[str, Any]],
    api_key: str | None = None,
) -> str:
    """Friendly brainstorming chat reply."""
    client = _get_client(api_key)
    recent = history[-8:]
    transcript = "\n".join(f"{m['role']}: {m['content']}" for m in recent if m.get("content"))
    prompt = (
        "You are Shorts Manager, a witty creative assistant that helps plan funny stylized 3D animated Shorts "
        "in Levantine Arabic or English (using Google Flow + Nano Banana + FFmpeg). "
        "Reply concisely and helpfully in the same language the user uses.\n\n"
        f"Recent chat:\n{transcript}\n\n"
        f"User: {user_message}"
    )
    resp = client.models.generate_content(model=get_runtime_model(), contents=prompt)
    return (resp.text or "").strip()


def generate_script_plan(
    user_request: str,
    language: str = "ar-levantine",
    target_duration: int = 30,
    previous_plan: ShortScriptPlan | None = None,
    api_key: str | None = None,
) -> ShortScriptPlan:
    """Generate or revise a structured ShortScriptPlan via Gemini JSON schema output."""
    client = _get_client(api_key)

    if previous_plan is not None:
        user_prompt = (
            f"Revise the existing Short plan below based on the user's feedback.\n"
            f"Target language: {language}\n"
            f"Target duration: ~{target_duration} seconds\n\n"
            f"Existing plan JSON:\n{json.dumps(previous_plan.model_dump(), ensure_ascii=False, indent=2)}\n\n"
            f"User feedback:\n{user_request}"
        )
    else:
        user_prompt = (
            f"Create a new funny, engaging Short plan for this idea.\n"
            f"Target language: {language}\n"
            f"Target duration: ~{target_duration} seconds\n\n"
            f"Idea:\n{user_request}"
        )

    response = client.models.generate_content(
        model=get_runtime_model(),
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=_SYSTEM_SCRIPT_PROMPT,
            response_mime_type="application/json",
            response_schema=ShortScriptPlan,
            temperature=0.85,
        ),
    )

    if getattr(response, "parsed", None) is not None and isinstance(response.parsed, ShortScriptPlan):
        return response.parsed
    return ShortScriptPlan.model_validate_json(response.text)


def generate_character_image(
    prompt: str,
    output_path: Path,
    api_key: str | None = None,
) -> Path:
    """Generate a character reference image using Gemini image model (Nano Banana)."""
    client = _get_client(api_key)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    response = client.models.generate_content(
        model=GEMINI_IMAGE_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE", "TEXT"],
        ),
    )

    for part in response.candidates[0].content.parts:
        if getattr(part, "inline_data", None) is not None and part.inline_data.data:
            img = Image.open(BytesIO(part.inline_data.data))
            img.save(output_path)
            return output_path

    raise RuntimeError(
        "The image model did not return an image. Check GEMINI_IMAGE_MODEL or use the prompt directly in Nano Banana."
    )
