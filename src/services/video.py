from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Iterable

from PIL import Image, ImageDraw, ImageFont

from src.config import BGM_VOLUME, VIDEO_FPS, VIDEO_HEIGHT, VIDEO_WIDTH
from src.utils.files import find_arabic_font


def is_ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg command failed:\n{' '.join(cmd)}\n\n{proc.stderr[-1200:]}")


def get_media_duration(path: Path) -> float:
    """Read media duration via ffprobe."""
    if shutil.which("ffprobe") is None:
        return 0.0
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        return 0.0
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return 0.0


def generate_placeholder_clip(
    output_mp4: Path,
    scene_number: int,
    label: str,
    duration: float = 5.0,
    bg_color: tuple[int, int, int] = (36, 52, 71),
) -> Path:
    """Create a clean 9:16 animated placeholder clip when Flow clips aren't attached yet."""
    img_path = output_mp4.with_suffix(".png")
    img = Image.new("RGB", (VIDEO_WIDTH, VIDEO_HEIGHT), bg_color)
    draw = ImageDraw.Draw(img)

    # Simple stylized hills + ground inspired by clean 3D explainer backgrounds
    draw.rectangle([0, 1280, VIDEO_WIDTH, VIDEO_HEIGHT], fill=(196, 178, 132))
    draw.ellipse([-180, 980, 760, 1460], fill=(95, 142, 92))
    draw.ellipse([320, 1020, 1260, 1500], fill=(112, 160, 105))

    # Minimal placeholder card
    draw.rounded_rectangle([110, 660, 970, 1140], radius=36, fill=(22, 28, 38), outline=(255, 174, 41), width=6)

    _, font_path = find_arabic_font()
    title_font = ImageFont.truetype(str(font_path), 74) if font_path else ImageFont.load_default()
    body_font = ImageFont.truetype(str(font_path), 40) if font_path else ImageFont.load_default()

    draw.text((VIDEO_WIDTH // 2, 790), f"SCENE {scene_number}", fill=(255, 195, 70), font=title_font, anchor="mm")
    draw.text((VIDEO_WIDTH // 2, 910), "Upload Google Flow MP4 clip", fill=(235, 240, 245), font=body_font, anchor="mm")
    draw.text((VIDEO_WIDTH // 2, 985), "to replace this preview", fill=(180, 192, 205), font=body_font, anchor="mm")
    short_label = (label[:42] + "...") if len(label) > 45 else label
    draw.text((VIDEO_WIDTH // 2, 1070), short_label, fill=(130, 210, 255), font=body_font, anchor="mm")
    img.save(img_path)

    dur = max(2.0, duration)
    frames = int(dur * VIDEO_FPS)
    cmd = [
        "ffmpeg",
        "-y",
        "-loop",
        "1",
        "-i",
        str(img_path),
        "-vf",
        f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT},zoompan=z='min(zoom+0.0008,1.08)':d={frames}:s={VIDEO_WIDTH}x{VIDEO_HEIGHT}:fps={VIDEO_FPS}",
        "-t",
        f"{dur:.2f}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(VIDEO_FPS),
        "-an",
        str(output_mp4),
    ]
    _run(cmd)
    return output_mp4


def _escape_ffmpeg_path(path: Path) -> str:
    """Escape Windows path for FFmpeg subtitles/ass filter."""
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:")


def has_audio_stream(path: Path) -> bool:
    """Return True if the media file contains at least one audio stream."""
    if shutil.which("ffprobe") is None:
        return False
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "a",
        "-show_entries",
        "stream=index",
        "-of",
        "csv=p=0",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode == 0 and bool(proc.stdout.strip())


def render_short_video(
    scene_clips: Iterable[Path],
    voiceover_mp3: Path,
    ass_subtitles: Path | None,
    output_mp4: Path,
    bgm_path: Path | None = None,
    bgm_volume: float = BGM_VOLUME,
    cover_jpg: Path | None = None,
    keep_flow_audio: bool = False,
) -> Path:
    """Normalize & stitch 9:16 clips, keep Flow audio or mix edge-tts voiceover, burn ASS captions."""
    if not is_ffmpeg_available():
        raise RuntimeError(
            "FFmpeg is not installed or not on PATH. Install it with: winget install Gyan.FFmpeg"
        )

    clips = [Path(c) for c in scene_clips if Path(c).exists()]
    if not clips:
        raise ValueError("No valid scene clips provided for rendering.")

    work_dir = output_mp4.parent / "_tmp_render"
    work_dir.mkdir(parents=True, exist_ok=True)

    normalized: list[Path] = []
    for idx, clip in enumerate(clips, start=1):
        norm = work_dir / f"norm_{idx:02d}.mp4"
        vf_norm = (
            f"scale={VIDEO_WIDTH}:{VIDEO_HEIGHT}:force_original_aspect_ratio=increase,"
            f"crop={VIDEO_WIDTH}:{VIDEO_HEIGHT},fps={VIDEO_FPS},format=yuv420p"
        )
        if keep_flow_audio:
            if has_audio_stream(clip):
                cmd = [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(clip),
                    "-vf",
                    vf_norm,
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "21",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-ar",
                    "44100",
                    "-ac",
                    "2",
                    str(norm),
                ]
            else:
                dur = max(get_media_duration(clip), 1.0)
                cmd = [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(clip),
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=channel_layout=stereo:sample_rate=44100",
                    "-vf",
                    vf_norm,
                    "-t",
                    f"{dur:.2f}",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "veryfast",
                    "-crf",
                    "21",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-shortest",
                    str(norm),
                ]
        else:
            cmd = [
                "ffmpeg",
                "-y",
                "-i",
                str(clip),
                "-vf",
                vf_norm,
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "21",
                "-an",
                str(norm),
            ]
        _run(cmd)
        normalized.append(norm)

    concat_list = work_dir / "concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in normalized) + "\n",
        encoding="utf-8",
    )

    stitched = work_dir / "stitched.mp4"
    _run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c",
            "copy",
            str(stitched),
        ]
    )

    vf_chain = f"ass='{_escape_ffmpeg_path(ass_subtitles)}'" if ass_subtitles and ass_subtitles.exists() else None

    if keep_flow_audio:
        target_dur = max(get_media_duration(stitched), 2.0)
        if bgm_path and bgm_path.exists():
            v_filter = f"[0:v]{vf_chain}[v];" if vf_chain else "[0:v]null[v];"
            cmd = [
                "ffmpeg",
                "-y",
                "-i",
                str(stitched),
                "-stream_loop",
                "-1",
                "-i",
                str(bgm_path),
                "-filter_complex",
                f"{v_filter}[1:a]volume={bgm_volume:.2f}[bgm];[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[a]",
                "-map",
                "[v]",
                "-map",
                "[a]",
                "-t",
                f"{target_dur:.2f}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(output_mp4),
            ]
        else:
            cmd = [
                "ffmpeg",
                "-y",
                "-i",
                str(stitched),
                *(["-vf", vf_chain] if vf_chain else []),
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(output_mp4),
            ]
    else:
        voice_dur = get_media_duration(voiceover_mp3)
        target_dur = max(voice_dur + 0.35, 2.0) if voice_dur > 0 else get_media_duration(stitched)

        if bgm_path and bgm_path.exists():
            v_filter = f"[0:v]{vf_chain}[v];" if vf_chain else "[0:v]null[v];"
            cmd = [
                "ffmpeg",
                "-y",
                "-stream_loop",
                "-1",
                "-i",
                str(stitched),
                "-i",
                str(voiceover_mp3),
                "-stream_loop",
                "-1",
                "-i",
                str(bgm_path),
                "-filter_complex",
                f"{v_filter}[2:a]volume={bgm_volume:.2f}[bgm];[1:a][bgm]amix=inputs=2:duration=first:dropout_transition=2[a]",
                "-map",
                "[v]",
                "-map",
                "[a]",
                "-t",
                f"{target_dur:.2f}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(output_mp4),
            ]
        else:
            cmd = [
                "ffmpeg",
                "-y",
                "-stream_loop",
                "-1",
                "-i",
                str(stitched),
                "-i",
                str(voiceover_mp3),
                *(["-vf", vf_chain] if vf_chain else []),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-t",
                f"{target_dur:.2f}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "20",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(output_mp4),
            ]

    _run(cmd)

    if cover_jpg is not None:
        seek = min(1.0, max(0.1, target_dur * 0.2))
        _run(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{seek:.2f}",
                "-i",
                str(output_mp4),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(cover_jpg),
            ]
        )

    return output_mp4
