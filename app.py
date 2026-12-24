from __future__ import annotations

import sqlite3
import uuid
from pathlib import Path
from typing import Any

import streamlit as st
from langgraph.types import Command

from src.config import CAPTION_STYLES, CHECKPOINT_DB, DEFAULT_VOICE, VOICE_OPTIONS, get_runtime_api_key, get_runtime_model
from src.graph.workflow import build_shorts_graph
from src.models import ShortScriptPlan
from src.services.llm import generate_character_image
from src.services.video import is_ffmpeg_available
from src.utils.files import get_project_dir

st.set_page_config(
    page_title="Shorts Manager — LangGraph Studio",
    page_icon="🎬",
    layout="wide",
)


@st.cache_resource
def get_graph():
    return build_shorts_graph()


def get_thread_config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def get_current_state(thread_id: str) -> dict[str, Any]:
    snapshot = get_graph().get_state(get_thread_config(thread_id))
    return dict(snapshot.values) if snapshot and snapshot.values else {}


def get_pending_interrupt(thread_id: str) -> dict[str, Any] | None:
    snapshot = get_graph().get_state(get_thread_config(thread_id))
    if not snapshot or not snapshot.tasks:
        return None
    for task in snapshot.tasks:
        if getattr(task, "interrupts", None):
            return task.interrupts[0].value
    return None


def list_saved_threads() -> list[tuple[str, str]]:
    """Return list of (thread_id, label) for threads saved in SQLite that have a plan."""
    if not CHECKPOINT_DB.exists():
        return []
    try:
        conn = sqlite3.connect(str(CHECKPOINT_DB))
        rows = conn.execute("SELECT DISTINCT thread_id FROM checkpoints").fetchall()
        conn.close()
    except Exception:
        return []
    results: list[tuple[str, str]] = []
    graph = get_graph()
    for (tid,) in reversed(rows):
        try:
            snap = graph.get_state(get_thread_config(tid))
            vals = dict(snap.values) if snap and snap.values else {}
            plan = vals.get("plan")
            if plan and isinstance(plan, dict) and plan.get("title"):
                stage = vals.get("stage", "saved")
                results.append((tid, f"{plan['title']} ({stage})"))
        except Exception:
            continue
    return results


def reset_thread():
    new_id = f"short-{uuid.uuid4().hex[:8]}"
    st.session_state["thread_id"] = new_id
    st.query_params["thread"] = new_id
    st.session_state["uploaded_clips"] = {}
    st.session_state["last_error"] = ""


if "thread_id" not in st.session_state:
    qp_thread = st.query_params.get("thread")
    if qp_thread:
        st.session_state["thread_id"] = qp_thread
    else:
        reset_thread()
if "uploaded_clips" not in st.session_state:
    st.session_state["uploaded_clips"] = {}
if "last_error" not in st.session_state:
    st.session_state["last_error"] = ""

# -------------------- Sidebar --------------------
with st.sidebar:
    st.title("🎬 Shorts Manager")
    st.caption("Levantine 3D Shorts · Google Flow + Nano Banana + FFmpeg")

    if st.button("➕ New Short Chat", use_container_width=True, type="primary"):
        reset_thread()
        st.rerun()

    saved_threads = list_saved_threads()
    if saved_threads:
        thread_ids = [t[0] for t in saved_threads]
        labels = {t[0]: t[1] for t in saved_threads}
        current_tid = st.session_state["thread_id"]
        options = [current_tid] + [t for t in thread_ids if t != current_tid]
        selected_tid = st.selectbox(
            "Saved Shorts",
            options=options,
            index=0,
            format_func=lambda tid: labels.get(tid, f"Current ({tid})"),
        )
        if selected_tid != current_tid:
            st.session_state["thread_id"] = selected_tid
            st.query_params["thread"] = selected_tid
            st.session_state["uploaded_clips"] = {}
            st.session_state["last_error"] = ""
            st.rerun()

    st.divider()
    api_key_input = st.text_input(
        "Gemini API Key",
        value=get_runtime_api_key(),
        type="password",
        help="Free key from Google AI Studio (or set GEMINI_API_KEY in .env).",
    )

    language = st.selectbox(
        "Language / Dialect",
        options=["ar-levantine", "en"],
        format_func=lambda x: "Levantine Arabic (شامي / لبناني / أردني)" if x == "ar-levantine" else "English",
        index=0,
    )

    default_voice_idx = list(VOICE_OPTIONS.values()).index(DEFAULT_VOICE) if DEFAULT_VOICE in VOICE_OPTIONS.values() else 0
    voice_label = st.selectbox(
        "Voiceover (edge-tts)",
        options=list(VOICE_OPTIONS.keys()),
        index=default_voice_idx,
    )
    voice = VOICE_OPTIONS[voice_label]

    caption_style = st.selectbox(
        "Caption Style",
        options=list(CAPTION_STYLES.keys()),
        index=0,
    )

    target_duration = st.slider("Target Duration (seconds)", min_value=15, max_value=60, value=30, step=5)

    shape_arabic = st.checkbox(
        "Manual Arabic Shaping",
        value=False,
        help="Leave OFF if your FFmpeg/libass shapes Arabic natively. Turn ON only if Arabic letters appear disconnected.",
    )

    audio_mode = st.selectbox(
        "Audio Source",
        options=["flow", "tts"],
        index=0,
        format_func=lambda x: "Keep Google Flow Original Audio" if x == "flow" else "edge-tts Voiceover",
        help="Keep Google Flow's native audio (much more natural) or replace it with edge-tts.",
    )

    overlay_mode = st.selectbox(
        "Video Overlays",
        options=["none", "hook_only", "full"],
        index=0,
        format_func=lambda x: {
            "none": "None (Clean Video)",
            "hook_only": "Top Hook Banner Only",
            "full": "Hook + Arabic Captions",
        }[x],
        help="Turn off Arabic captions if your Google Flow clips already look clean.",
    )

    st.divider()
    ffmpeg_ok = is_ffmpeg_available()
    if ffmpeg_ok:
        st.success("FFmpeg: Ready")
    else:
        st.error("FFmpeg: Not found on PATH")
        st.caption("Install with: `winget install Gyan.FFmpeg` and restart terminal.")

    st.caption(f"Model: `{get_runtime_model()}`")
    st.caption(f"Thread ID: `{st.session_state['thread_id']}`")


# -------------------- Helpers --------------------
def invoke_graph(payload: dict[str, Any] | Command):
    graph = get_graph()
    cfg = get_thread_config(st.session_state["thread_id"])
    st.session_state["last_error"] = ""
    try:
        graph.invoke(payload, config=cfg)
    except Exception as exc:
        st.session_state["last_error"] = f"{type(exc).__name__}: {exc}"


# -------------------- Main Header --------------------
st.header("Shorts Manager Chat")
st.caption(
    "Describe your Short idea below. I'll write a funny Levantine script, design characters + **Nano Banana** & **Google Flow** prompts, "
    "pause for your approval, stitch your clips with **FFmpeg**, and export bundles for YouTube, Instagram, Facebook & TikTok."
)

thread_id = st.session_state["thread_id"]
state = get_current_state(thread_id)
pending = get_pending_interrupt(thread_id)
messages: list[dict[str, Any]] = state.get("messages") or []

if not messages:
    with st.chat_message("assistant"):
        st.markdown(
            "أهلاً! شو فكرة الشورت يلي بدك نعمله اليوم؟\n\n"
            "Try something like:\n"
            "- *«اعمل شورت مضحك 30 ثانية عن شخص عم يحاول يصلح حنفية وبتنفجر فيه»*\n"
            "- *«Make a funny Levantine short about arguing with a Wi-Fi router at 2 AM»*"
        )

for msg in messages:
    with st.chat_message(msg.get("role", "assistant")):
        st.markdown(msg.get("content", ""))

if st.session_state.get("last_error"):
    st.error(st.session_state["last_error"])


# -------------------- Gate 1: Script & Flow Prompts --------------------
if pending and pending.get("gate") == "script_approval" and state.get("plan"):
    plan = ShortScriptPlan.model_validate(state["plan"])
    with st.container(border=True):
        st.subheader("📝 Gate 1 — Approve Script & Google Flow Prompts")
        st.markdown(f"**Top Hook Banner:** `{plan.hook_banner}`")

        tab_script, tab_chars, tab_scenes, tab_copy = st.tabs(
            ["Script", "Characters (Nano Banana)", "Google Flow Prompts", "4-Platform Copy"]
        )

        with tab_script:
            st.markdown(plan.full_script)

        with tab_chars:
            project_dir = get_project_dir(thread_id)
            for idx, ch in enumerate(plan.characters):
                st.markdown(f"**{ch.name}** — *{ch.role}*")
                st.write(ch.visual_description)
                st.code(ch.nano_banana_prompt, language="text")
                char_img_path = project_dir / "characters" / f"char_{idx+1}.png"
                col_btn, col_img = st.columns([1, 2])
                with col_btn:
                    if st.button(f"Generate {ch.name} Image", key=f"gen_char_{idx}"):
                        with st.spinner("Generating character reference with Nano Banana..."):
                            try:
                                generate_character_image(
                                    prompt=ch.nano_banana_prompt,
                                    output_path=char_img_path,
                                    api_key=api_key_input,
                                )
                                st.success("Saved!")
                            except Exception as exc:
                                st.warning(str(exc))
                with col_img:
                    if char_img_path.exists():
                        st.image(str(char_img_path), width=220)

        with tab_scenes:
            for sc in plan.scenes:
                with st.expander(f"Scene {sc.scene_number} (~{sc.duration_seconds:.0f}s) — {sc.visual_summary}", expanded=True):
                    st.caption(f"Narration: {sc.narration_text}")
                    st.code(sc.flow_prompt, language="text")

        with tab_copy:
            pc = plan.platform_copy
            st.markdown(f"**YouTube Shorts Title:** {pc.youtube_title}")
            st.markdown(f"**YouTube Description:** {pc.youtube_description}")
            st.markdown(f"**Instagram Reels:** {pc.instagram_caption}")
            st.markdown(f"**Facebook Reels:** {pc.facebook_caption}")
            st.markdown(f"**TikTok:** {pc.tiktok_caption}")

        revise_feedback = st.text_input(
            "Want changes before generating voiceover?",
            placeholder="e.g. Make the ending punchier, add a funnier Levantine joke...",
            key="gate1_feedback",
        )
        col_approve, col_revise = st.columns(2)
        with col_approve:
            if st.button("✅ Approve Script & Generate Voiceover", type="primary", use_container_width=True):
                with st.spinner("Generating Levantine voiceover & caption timings..."):
                    invoke_graph(Command(resume={"action": "approve"}))
                st.rerun()
        with col_revise:
            if st.button("🔄 Revise Script", use_container_width=True):
                with st.spinner("Revising script with Gemini..."):
                    invoke_graph(Command(resume={"action": "revise", "feedback": revise_feedback}))
                st.rerun()


# -------------------- Gate 2: Attach Google Flow Clips --------------------
elif pending and pending.get("gate") == "clips" and state.get("plan"):
    plan = ShortScriptPlan.model_validate(state["plan"])
    project_dir = get_project_dir(thread_id)
    with st.container(border=True):
        st.subheader("🎥 Gate 2 — Upload Google Flow Clips")
        if state.get("voiceover_path") and Path(state["voiceover_path"]).exists():
            st.audio(state["voiceover_path"])
            st.caption("Listen to your Levantine voiceover while generating your Google Flow clips!")

        if plan.characters:
            with st.expander("👤 Characters (Nano Banana Reference Prompts)", expanded=True):
                for idx, ch in enumerate(plan.characters):
                    st.markdown(f"**{ch.name}** — *{ch.role}*")
                    st.write(ch.visual_description)
                    st.code(ch.nano_banana_prompt, language="text")
                    char_img_path = project_dir / "characters" / f"char_{idx+1}.png"
                    col_btn, col_img = st.columns([1, 2])
                    with col_btn:
                        if st.button(f"Generate {ch.name} Image", key=f"g2_gen_char_{idx}"):
                            with st.spinner("Generating character reference with Nano Banana..."):
                                try:
                                    generate_character_image(
                                        prompt=ch.nano_banana_prompt,
                                        output_path=char_img_path,
                                        api_key=api_key_input,
                                    )
                                    st.success("Saved!")
                                except Exception as exc:
                                    st.warning(str(exc))
                    with col_img:
                        if char_img_path.exists():
                            st.image(str(char_img_path), width=220)

        clips_map: dict[str, str] = dict(st.session_state.get("uploaded_clips") or {})

        for sc in plan.scenes:
            with st.expander(f"Scene {sc.scene_number} (~{sc.duration_seconds:.0f}s) — {sc.visual_summary}", expanded=True):
                st.code(sc.flow_prompt, language="text")
                uploaded = st.file_uploader(
                    f"Upload Flow MP4 for Scene {sc.scene_number}",
                    type=["mp4", "mov", "webm"],
                    key=f"clip_upload_{sc.scene_number}",
                )
                if uploaded is not None:
                    dest = project_dir / "clips" / f"scene_{sc.scene_number:02d}_{uploaded.name}"
                    dest.write_bytes(uploaded.read())
                    clips_map[str(sc.scene_number)] = str(dest)
                    st.session_state["uploaded_clips"] = clips_map
                    st.success(f"Attached: {uploaded.name}")
                elif str(sc.scene_number) in clips_map:
                    st.info(f"Using: {Path(clips_map[str(sc.scene_number)]).name}")

        col_render, col_placeholder = st.columns(2)
        with col_render:
            if st.button("🎬 Render Video with FFmpeg", type="primary", use_container_width=True, disabled=not ffmpeg_ok):
                with st.spinner("Stitching clips, audio & Arabic captions with FFmpeg..."):
                    invoke_graph(
                        Command(
                            resume={
                                "scene_clips": clips_map,
                                "caption_style": caption_style,
                                "shape_arabic": shape_arabic,
                                "audio_mode": audio_mode,
                                "overlay_mode": overlay_mode,
                            }
                        )
                    )
                st.rerun()
        with col_placeholder:
            if st.button("🧪 Use Preview Placeholders (Missing Scenes)", use_container_width=True, disabled=not ffmpeg_ok):
                with st.spinner("Generating animated placeholders & rendering preview..."):
                    invoke_graph(
                        Command(
                            resume={
                                "scene_clips": clips_map,
                                "caption_style": caption_style,
                                "shape_arabic": shape_arabic,
                                "audio_mode": audio_mode,
                                "overlay_mode": overlay_mode,
                            }
                        )
                    )
                st.rerun()


# -------------------- Gate 3: Preview & Approve Export --------------------
elif pending and pending.get("gate") == "export_approval" and state.get("rendered_mp4"):
    with st.container(border=True):
        st.subheader("👀 Gate 3 — Preview & Approve Local Export")
        col_vid, col_ctrl = st.columns([1, 1])
        with col_vid:
            st.video(Path(state["rendered_mp4"]).read_bytes())
        with col_ctrl:
            st.markdown("Check your **Levantine voiceover**, **top hook banner**, and **Arabic caption sync**.")
            st.info(
                "Tip: If Arabic letters look disconnected in your FFmpeg build, toggle **Manual Arabic Shaping** in the sidebar and click **Re-render**."
            )
            if st.button("📦 Approve & Export 4-Platform Bundle", type="primary", use_container_width=True):
                with st.spinner("Building local export bundle..."):
                    invoke_graph(Command(resume={"action": "export"}))
                st.rerun()
            if st.button("🔄 Re-render with Current Caption Settings", use_container_width=True, disabled=not ffmpeg_ok):
                with st.spinner("Re-rendering video..."):
                    invoke_graph(
                        Command(
                            resume={
                                "action": "rerender",
                                "caption_style": caption_style,
                                "shape_arabic": shape_arabic,
                                "audio_mode": audio_mode,
                                "overlay_mode": overlay_mode,
                            }
                        )
                    )
                st.rerun()


# -------------------- Export Complete Card --------------------
elif state.get("stage") == "exported" and state.get("export_dir"):
    export_dir = Path(state["export_dir"])
    with st.container(border=True):
        st.subheader("✅ Export Bundle Ready")
        st.code(str(export_dir), language="text")
        if (export_dir / "final_short.mp4").exists():
            col_v, col_p = st.columns([1, 1])
            with col_v:
                st.video(str(export_dir / "final_short.mp4"))
            with col_p:
                post_pack = export_dir / "post_pack.md"
                if post_pack.exists():
                    st.markdown(post_pack.read_text(encoding="utf-8"))


# -------------------- Chat Input --------------------
prompt_text = st.chat_input("Describe your Short idea or ask a question...")
if prompt_text:
    payload = {
        "thread_id": thread_id,
        "user_input": prompt_text,
        "language": language,
        "voice": voice,
        "caption_style": caption_style,
        "target_duration": target_duration,
        "shape_arabic": shape_arabic,
        "audio_mode": audio_mode,
        "overlay_mode": overlay_mode,
        "api_key": api_key_input,
    }
    with st.spinner("Thinking with LangGraph + Gemini..."):
        invoke_graph(payload)
    st.rerun()
