from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from langgraph.types import interrupt

from src.models import ShortScriptPlan
from src.services.captions import build_captions
from src.services.exporter import build_export_bundle
from src.services.flow_pack import format_flow_pack_markdown
from src.services.llm import chat_reply, classify_intent, generate_script_plan
from src.services.tts import synthesize_voiceover
from src.services.video import generate_placeholder_clip, get_media_duration, render_short_video
from src.utils.files import get_project_dir


def _append_msg(state: dict[str, Any], role: str, content: str) -> list[dict[str, Any]]:
    msgs = list(state.get("messages") or [])
    msgs.append({"role": role, "content": content})
    return msgs


def intent_router_node(state: dict[str, Any]) -> dict[str, Any]:
    user_input = (state.get("user_input") or "").strip()
    has_plan = bool(state.get("plan"))
    intent = classify_intent(
        user_message=user_input,
        has_active_plan=has_plan,
        api_key=state.get("api_key"),
    )
    return {
        "intent": intent,
        "messages": _append_msg(state, "user", user_input),
        "last_error": "",
    }


def chat_reply_node(state: dict[str, Any]) -> dict[str, Any]:
    reply = chat_reply(
        user_message=state.get("user_input", ""),
        history=state.get("messages") or [],
        api_key=state.get("api_key"),
    )
    return {
        "messages": _append_msg(state, "assistant", reply),
    }


def script_and_scenes_node(state: dict[str, Any]) -> dict[str, Any]:
    previous = ShortScriptPlan.model_validate(state["plan"]) if state.get("plan") and state.get("intent") == "revise" else None
    plan = generate_script_plan(
        user_request=state.get("user_input", ""),
        language=state.get("language", "ar-levantine"),
        target_duration=int(state.get("target_duration", 30)),
        previous_plan=previous,
        api_key=state.get("api_key"),
    )
    flow_pack_md = format_flow_pack_markdown(plan)
    summary = (
        f"I drafted **{plan.title}**!\n\n"
        f"**Top Hook Banner:** {plan.hook_banner}\n\n"
        f"**Script:**\n{plan.full_script}\n\n"
        f"**Characters:** {len(plan.characters)} | **Scenes:** {len(plan.scenes)}\n\n"
        "Review the script and Google Flow prompts below. Click **Approve Script** or ask for revisions."
    )
    return {
        "plan": plan.model_dump(),
        "flow_pack_md": flow_pack_md,
        "stage": "await_script_approval",
        "messages": _append_msg(state, "assistant", summary),
    }


def gate_script_approval_node(state: dict[str, Any]) -> dict[str, Any]:
    """Pause in chat for Gate 1: approve script or send revision feedback."""
    decision = interrupt(
        {
            "gate": "script_approval",
            "title": "Gate 1: Approve Script & Google Flow Prompts",
        }
    )
    if isinstance(decision, dict) and decision.get("action") == "revise":
        feedback = decision.get("feedback", "").strip()
        return {
            "user_input": feedback or "Make it funnier and punchier.",
            "intent": "revise",
        }
    return {"intent": "approved"}


def prepare_audio_and_captions_node(state: dict[str, Any]) -> dict[str, Any]:
    plan = ShortScriptPlan.model_validate(state["plan"])
    project_dir = get_project_dir(state.get("thread_id", "default"))

    voiceover_mp3 = project_dir / "audio" / "voiceover.mp3"
    timings_json = project_dir / "audio" / "timings.json"
    tts_data = synthesize_voiceover(
        text=plan.full_script,
        voice=state.get("voice", "ar-SY-LaithNeural"),
        output_mp3=voiceover_mp3,
        timings_json=timings_json,
    )

    ass_path = project_dir / "audio" / "captions.ass"
    srt_path = project_dir / "audio" / "captions.srt"
    build_captions(
        hook_banner=plan.hook_banner,
        full_script=plan.full_script,
        timings=tts_data.get("timings", []),
        total_duration=tts_data.get("duration", 0.0),
        output_ass=ass_path,
        output_srt=srt_path,
        style_name=state.get("caption_style", "Classic Bold (Reference)"),
        shape_arabic=bool(state.get("shape_arabic", False)),
    )

    msg = (
        f"Voiceover generated (`{state.get('voice', 'ar-SY-LaithNeural')}`) and Arabic captions timed!\n\n"
        "Now **Gate 2**: upload your **Google Flow MP4 clips** for each scene (or click **Use Preview Placeholders** to test the edit right away)."
    )
    return {
        "voiceover_path": str(voiceover_mp3),
        "timings_path": str(timings_json),
        "ass_path": str(ass_path),
        "srt_path": str(srt_path),
        "stage": "await_clips",
        "messages": _append_msg(state, "assistant", msg),
    }


def gate_clips_node(state: dict[str, Any]) -> dict[str, Any]:
    """Pause in chat for Gate 2: wait for Flow MP4 uploads or placeholder fallback."""
    decision = interrupt(
        {
            "gate": "clips",
            "title": "Gate 2: Attach Google Flow Scene Clips",
        }
    )
    if isinstance(decision, dict):
        return {
            "scene_clips": decision.get("scene_clips", state.get("scene_clips") or {}),
            "caption_style": decision.get("caption_style", state.get("caption_style")),
            "shape_arabic": decision.get("shape_arabic", state.get("shape_arabic", False)),
            "audio_mode": decision.get("audio_mode", state.get("audio_mode", "flow")),
            "overlay_mode": decision.get("overlay_mode", state.get("overlay_mode", "none")),
        }
    return {}


def render_video_node(state: dict[str, Any]) -> dict[str, Any]:
    plan = ShortScriptPlan.model_validate(state["plan"])
    project_dir = get_project_dir(state.get("thread_id", "default"))
    audio_mode = state.get("audio_mode", "flow")
    overlay_mode = state.get("overlay_mode", "none")
    keep_flow_audio = audio_mode == "flow"

    scene_clips_map: dict[str, str] = dict(state.get("scene_clips") or {})
    ordered_clips: list[Path] = []
    scene_durations: list[float] = []
    for scene in plan.scenes:
        key = str(scene.scene_number)
        clip_path_str = scene_clips_map.get(key)
        if clip_path_str and Path(clip_path_str).exists():
            clip_p = Path(clip_path_str)
        else:
            clip_p = project_dir / "clips" / f"placeholder_scene_{scene.scene_number:02d}.mp4"
            generate_placeholder_clip(
                output_mp4=clip_p,
                scene_number=scene.scene_number,
                label=scene.visual_summary,
                duration=scene.duration_seconds,
            )
            scene_clips_map[key] = str(clip_p)
        ordered_clips.append(clip_p)
        scene_durations.append(max(get_media_duration(clip_p), 1.0))

    # Build captions: use real Flow clip durations when keeping original Flow audio,
    # otherwise use edge-tts timing JSON.
    ass_path = project_dir / "audio" / "captions.ass"
    srt_path = project_dir / "audio" / "captions.srt"
    if keep_flow_audio:
        from src.services.tts import estimate_word_timings

        timings: list[dict[str, Any]] = []
        cursor = 0.0
        for scene, dur in zip(plan.scenes, scene_durations):
            scene_words = estimate_word_timings(scene.narration_text, max(dur - 0.15, 0.5))
            for w in scene_words:
                timings.append(
                    {
                        "type": "WordBoundary",
                        "text": w["text"],
                        "start": round(cursor + w["start"], 3),
                        "end": round(cursor + w["end"], 3),
                    }
                )
            cursor += dur
        total_dur = cursor
    else:
        timings_path = Path(state["timings_path"])
        tts_data = json.loads(timings_path.read_text(encoding="utf-8")) if timings_path.exists() else {}
        timings = tts_data.get("timings", [])
        total_dur = tts_data.get("duration", 0.0)

    ass_to_burn: Path | None = None
    if overlay_mode != "none":
        build_captions(
            hook_banner=plan.hook_banner,
            full_script="" if overlay_mode == "hook_only" else plan.full_script,
            timings=[] if overlay_mode == "hook_only" else timings,
            total_duration=total_dur,
            output_ass=ass_path,
            output_srt=srt_path,
            style_name=state.get("caption_style", "Classic Bold (Reference)"),
            shape_arabic=bool(state.get("shape_arabic", False)),
        )
        ass_to_burn = ass_path

    rendered_mp4 = project_dir / "renders" / "preview_short.mp4"
    cover_jpg = project_dir / "renders" / "cover_frame.jpg"
    render_short_video(
        scene_clips=ordered_clips,
        voiceover_mp3=Path(state["voiceover_path"]),
        ass_subtitles=ass_to_burn,
        output_mp4=rendered_mp4,
        cover_jpg=cover_jpg,
        keep_flow_audio=keep_flow_audio,
    )

    return {
        "scene_clips": scene_clips_map,
        "audio_mode": audio_mode,
        "overlay_mode": overlay_mode,
        "ass_path": str(ass_path),
        "srt_path": str(srt_path),
        "rendered_mp4": str(rendered_mp4),
        "cover_jpg": str(cover_jpg),
        "stage": "await_export_approval",
        "messages": _append_msg(
            state,
            "assistant",
            "Rendered your `1080×1920` Short! Preview it below — approve to export your ready-to-post bundle for YouTube, Instagram, Facebook, and TikTok.",
        ),
    }


def gate_export_approval_node(state: dict[str, Any]) -> dict[str, Any]:
    """Pause in chat for Gate 3: preview rendered video and approve export or re-render."""
    decision = interrupt(
        {
            "gate": "export_approval",
            "title": "Gate 3: Preview & Approve Local Export",
        }
    )
    if isinstance(decision, dict) and decision.get("action") == "rerender":
        return {
            "caption_style": decision.get("caption_style", state.get("caption_style")),
            "shape_arabic": decision.get("shape_arabic", state.get("shape_arabic", False)),
            "audio_mode": decision.get("audio_mode", state.get("audio_mode", "flow")),
            "overlay_mode": decision.get("overlay_mode", state.get("overlay_mode", "none")),
            "scene_clips": decision.get("scene_clips", state.get("scene_clips") or {}),
            "intent": "rerender",
        }
    return {"intent": "export"}


def export_bundle_node(state: dict[str, Any]) -> dict[str, Any]:
    plan = ShortScriptPlan.model_validate(state["plan"])
    export_dir = build_export_bundle(
        plan=plan,
        rendered_mp4=Path(state["rendered_mp4"]),
        cover_jpg=Path(state["cover_jpg"]) if state.get("cover_jpg") else None,
        ass_path=Path(state["ass_path"]) if state.get("ass_path") else None,
        srt_path=Path(state["srt_path"]) if state.get("srt_path") else None,
    )
    return {
        "export_dir": str(export_dir),
        "stage": "exported",
        "messages": _append_msg(
            state,
            "assistant",
            f"Exported! Your ready-to-post bundle is saved at:\n`{export_dir}`\n\nIncludes `final_short.mp4`, `cover_frame.jpg`, `captions.ass`, `captions.srt`, `flow_prompts.md`, `post_pack.md`, and `metadata.json`.",
        ),
    }
