from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import edge_tts


async def _synthesize_async(
    text: str,
    voice: str,
    output_mp3: Path,
    rate: str = "+5%",
) -> list[dict[str, Any]]:
    """Synthesize speech with edge-tts and collect word/sentence boundary timings."""
    communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
    word_timings: list[dict[str, Any]] = []

    with open(output_mp3, "wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                # edge-tts offsets and durations are in 100-nanosecond ticks
                start_s = chunk["offset"] / 10_000_000.0
                dur_s = chunk["duration"] / 10_000_000.0
                word_timings.append(
                    {
                        "type": chunk["type"],
                        "text": chunk["text"],
                        "start": round(start_s, 3),
                        "end": round(start_s + max(dur_s, 0.12), 3),
                    }
                )
    return word_timings


def synthesize_voiceover(
    text: str,
    voice: str,
    output_mp3: Path,
    timings_json: Path | None = None,
    rate: str = "+5%",
) -> dict[str, Any]:
    """Generate MP3 voiceover + timing JSON synchronously (safe inside Streamlit)."""
    output_mp3.parent.mkdir(parents=True, exist_ok=True)
    clean_text = text.strip()
    if not clean_text:
        raise ValueError("Cannot synthesize empty voiceover text.")

    try:
        timings = asyncio.run(_synthesize_async(clean_text, voice, output_mp3, rate=rate))
    except RuntimeError:
        # Handle nested event loop edge case
        loop = asyncio.new_event_loop()
        try:
            timings = loop.run_until_complete(
                _synthesize_async(clean_text, voice, output_mp3, rate=rate)
            )
        finally:
            loop.close()

    duration = max((t["end"] for t in timings), default=0.0)
    payload = {
        "voice": voice,
        "text": clean_text,
        "duration": round(duration, 3),
        "timings": timings,
    }
    if timings_json is not None:
        timings_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def estimate_word_timings(text: str, total_duration: float) -> list[dict[str, Any]]:
    """Fallback proportional word timings if TTS only returned sentence boundaries."""
    words = [w for w in text.split() if w.strip()]
    if not words:
        return []
    total_chars = sum(len(w) for w in words) or 1
    cursor = 0.0
    result: list[dict[str, Any]] = []
    for w in words:
        span = max(0.16, (len(w) / total_chars) * max(total_duration, 1.0))
        result.append(
            {
                "type": "WordBoundary",
                "text": w,
                "start": round(cursor, 3),
                "end": round(cursor + span, 3),
            }
        )
        cursor += span
    return result
