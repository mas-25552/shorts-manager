from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from src.config import EXPORTS_DIR, FONTS_DIR, PROJECTS_DIR


def make_slug(text: str, fallback: str = "short") -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\-_ ]+", "", text).strip().lower()
    cleaned = re.sub(r"[\s_]+", "-", cleaned).strip("-")
    return cleaned[:40] or fallback


def get_project_dir(project_id: str) -> Path:
    path = PROJECTS_DIR / project_id
    for sub in ("clips", "audio", "renders", "characters"):
        (path / sub).mkdir(parents=True, exist_ok=True)
    return path


def create_export_dir(slug: str) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = EXPORTS_DIR / f"{stamp}_{make_slug(slug)}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def find_arabic_font() -> tuple[str, Path | None]:
    """Return (font_family_name, font_file_path_if_custom) for bold Arabic captions."""
    custom_candidates = [
        ("Cairo", FONTS_DIR / "Cairo-Bold.ttf"),
        ("Cairo", FONTS_DIR / "Cairo-Black.ttf"),
        ("Tajawal", FONTS_DIR / "Tajawal-Bold.ttf"),
        ("Noto Sans Arabic", FONTS_DIR / "NotoSansArabic-Bold.ttf"),
        ("Rubik", FONTS_DIR / "Rubik-Bold.ttf"),
    ]
    for family, path in custom_candidates:
        if path.exists():
            return family, path

    # Fallback to common Windows fonts that include Arabic glyphs
    win_fonts = Path(r"C:\Windows\Fonts")
    for family, filename in [
        ("Segoe UI", "segoeuib.ttf"),
        ("Arial", "arialbd.ttf"),
        ("Tahoma", "tahomabd.ttf"),
    ]:
        if (win_fonts / filename).exists():
            return family, win_fonts / filename

    # Fallback to common Linux/Docker fonts (installed via fonts-noto-core / fonts-dejavu-core)
    linux_candidates = [
        ("Noto Sans Arabic", Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf")),
        ("Noto Sans Arabic", Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf")),
        ("DejaVu Sans", Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")),
    ]
    for family, path in linux_candidates:
        if path.exists():
            return family, path

    return "Arial", None
