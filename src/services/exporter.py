from __future__ import annotations

import json
import shutil
from pathlib import Path

from src.models import ShortScriptPlan
from src.services.flow_pack import format_flow_pack_markdown
from src.utils.files import create_export_dir


def build_export_bundle(
    plan: ShortScriptPlan,
    rendered_mp4: Path,
    cover_jpg: Path | None,
    ass_path: Path | None,
    srt_path: Path | None,
) -> Path:
    """Copy final video + assets and write 4-platform copy pack into exports/<stamp>_<slug>/."""
    export_dir = create_export_dir(plan.slug or plan.title)

    if rendered_mp4 and rendered_mp4.exists():
        shutil.copy2(rendered_mp4, export_dir / "final_short.mp4")
    if cover_jpg and cover_jpg.exists():
        shutil.copy2(cover_jpg, export_dir / "cover_frame.jpg")
    if ass_path and ass_path.exists():
        shutil.copy2(ass_path, export_dir / "captions.ass")
    if srt_path and srt_path.exists():
        shutil.copy2(srt_path, export_dir / "captions.srt")

    (export_dir / "flow_prompts.md").write_text(
        format_flow_pack_markdown(plan),
        encoding="utf-8",
    )

    copy = plan.platform_copy
    tags = " ".join(h if h.startswith("#") else f"#{h}" for h in copy.hashtags)
    post_pack = f"""# {plan.title} — Ready-to-Post Pack

## YouTube Shorts
**Title:** {copy.youtube_title}

**Description:**
{copy.youtube_description}

---

## Instagram Reels
{copy.instagram_caption}

---

## Facebook Reels
{copy.facebook_caption}

---

## TikTok
{copy.tiktok_caption}

---

## Shared Hashtags
{tags}
"""
    (export_dir / "post_pack.md").write_text(post_pack, encoding="utf-8")

    metadata = {
        "title": plan.title,
        "slug": plan.slug,
        "language": plan.language,
        "hook_banner": plan.hook_banner,
        "full_script": plan.full_script,
        "platform_copy": copy.model_dump(),
        "files": {
            "video": "final_short.mp4",
            "cover": "cover_frame.jpg" if cover_jpg and cover_jpg.exists() else None,
            "captions_ass": "captions.ass" if ass_path and ass_path.exists() else None,
            "captions_srt": "captions.srt" if srt_path and srt_path.exists() else None,
            "flow_prompts": "flow_prompts.md",
            "post_pack": "post_pack.md",
        },
    }
    (export_dir / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return export_dir
