from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import arabic_reshaper
from bidi.algorithm import get_display

from src.config import CAPTION_STYLES, VIDEO_HEIGHT, VIDEO_WIDTH
from src.services.tts import estimate_word_timings
from src.utils.files import find_arabic_font

_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]")


def has_arabic(text: str) -> bool:
    return bool(_ARABIC_RE.search(text or ""))


def shape_for_ass(text: str) -> str:
    """Shape Arabic text for libass rendering so letters connect and read RTL properly."""
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    if has_arabic(cleaned):
        reshaped = arabic_reshaper.reshape(cleaned)
        return get_display(reshaped)
    return cleaned


def _format_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    centis = int(round((seconds - int(seconds)) * 100))
    if centis == 100:
        secs += 1
        centis = 0
    return f"{hrs}:{mins:02d}:{secs:02d}.{centis:02d}"


def _format_srt_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hrs = int(seconds // 3600)
    mins = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - int(seconds)) * 1000))
    if millis == 1000:
        secs += 1
        millis = 0
    return f"{hrs:02d}:{mins:02d}:{secs:02d},{millis:03d}"


def _group_words(
    word_timings: list[dict[str, Any]],
    words_per_chunk: int = 2,
) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    i = 0
    while i < len(word_timings):
        group = word_timings[i : i + words_per_chunk]
        text = " ".join(w["text"].strip() for w in group if w.get("text"))
        if text:
            chunks.append(
                {
                    "text": text,
                    "start": group[0]["start"],
                    "end": group[-1]["end"],
                }
            )
        i += words_per_chunk
    return chunks


def build_captions(
    hook_banner: str,
    full_script: str,
    timings: list[dict[str, Any]],
    total_duration: float,
    output_ass: Path,
    output_srt: Path | None = None,
    style_name: str = "Classic Bold (Reference)",
    words_per_chunk: int = 2,
    shape_arabic: bool = False,
) -> dict[str, str]:
    """Build bold ASS subtitles (top hook banner + synced bottom captions) and optional SRT.

    Note: Modern FFmpeg/libass builds with HarfBuzz shape Arabic automatically.
    Set shape_arabic=True only if your FFmpeg build renders disconnected Arabic glyphs.
    """
    style = CAPTION_STYLES.get(style_name, CAPTION_STYLES["Classic Bold (Reference)"])
    font_name, _ = find_arabic_font()

    word_events = [t for t in timings if t.get("type") == "WordBoundary" and t.get("text")]
    if not word_events:
        word_events = estimate_word_timings(full_script, total_duration)

    chunks = _group_words(word_events, words_per_chunk=words_per_chunk)
    effective_end = max(total_duration, (chunks[-1]["end"] if chunks else 3.0)) + 0.3

    def fmt(txt: str) -> str:
        t = txt.replace("\n", " ").strip()
        if shape_arabic:
            return shape_for_ass(t)
        return t

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {VIDEO_WIDTH}
PlayResY: {VIDEO_HEIGHT}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Hook,{font_name},{style['hook_fontsize']},{style['hook_primary']},&H000000FF,{style['hook_outline']},&H96000000,-1,0,0,0,100,100,0,0,1,{style['outline_width']},4,8,60,60,150,1
Style: Sub,{font_name},{style['sub_fontsize']},{style['sub_primary']},&H000000FF,{style['sub_outline']},&H96000000,-1,0,0,0,100,100,0,0,1,{style['outline_width']},3,2,60,60,340,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines: list[str] = [header.rstrip()]

    # Pinned top hook banner
    if hook_banner.strip():
        lines.append(
            f"Dialogue: 1,0:00:00.00,{_format_ass_time(effective_end)},Hook,,0,0,0,,{fmt(hook_banner)}"
        )

    # Dynamic bottom captions
    for chunk in chunks:
        lines.append(
            f"Dialogue: 0,{_format_ass_time(chunk['start'])},{_format_ass_time(chunk['end'])},Sub,,0,0,0,,{fmt(chunk['text'])}"
        )

    output_ass.parent.mkdir(parents=True, exist_ok=True)
    output_ass.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = {"ass_path": str(output_ass)}
    if output_srt is not None:
        srt_lines: list[str] = []
        for idx, chunk in enumerate(chunks, start=1):
            srt_lines.append(
                f"{idx}\n{_format_srt_time(chunk['start'])} --> {_format_srt_time(chunk['end'])}\n{chunk['text']}\n"
            )
        output_srt.write_text("\n".join(srt_lines), encoding="utf-8")
        result["srt_path"] = str(output_srt)
    return result
