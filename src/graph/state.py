from __future__ import annotations

from typing import Any, Literal, TypedDict


class ShortsState(TypedDict, total=False):
    thread_id: str
    messages: list[dict[str, Any]]
    user_input: str
    intent: Literal["chat", "create", "revise"]
    language: str
    voice: str
    caption_style: str
    target_duration: int
    shape_arabic: bool
    audio_mode: Literal["flow", "tts"]
    overlay_mode: Literal["none", "hook_only", "full"]
    api_key: str

    # Active project artifacts
    plan: dict[str, Any] | None
    stage: Literal["idle", "await_script_approval", "await_clips", "await_export_approval", "exported"]
    flow_pack_md: str
    voiceover_path: str
    timings_path: str
    ass_path: str
    srt_path: str
    scene_clips: dict[str, str]
    character_images: dict[str, str]
    rendered_mp4: str
    cover_jpg: str
    export_dir: str
    last_error: str
