from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class CharacterSpec(BaseModel):
    name: str = Field(description="Short catchy name for the character in this Short")
    role: str = Field(description="Role in the story (e.g. main narrator, grumpy shopkeeper)")
    visual_description: str = Field(
        description="Consistent English description of the stylized 3D cartoon character (head shape, face, outfit, colors, proportions)"
    )
    nano_banana_prompt: str = Field(
        description="Ready-to-paste image prompt for Nano Banana / Gemini image gen to create a clean 3D character reference sheet on a plain background"
    )


class SceneSpec(BaseModel):
    scene_number: int = Field(description="1-based scene number")
    duration_seconds: float = Field(default=6.0, description="Target clip duration in seconds (4-8s)")
    narration_text: str = Field(description="Exact spoken voiceover line for this scene in the target dialect")
    visual_summary: str = Field(description="Brief human-readable description of what happens visually")
    flow_prompt: str = Field(
        description="Complete English Google Flow (Veo) prompt for a 9:16 vertical stylized 3D cartoon animated shot, referencing the character consistently"
    )


class PlatformCopy(BaseModel):
    youtube_title: str = Field(description="Punchy YouTube Shorts title (< 70 chars)")
    youtube_description: str = Field(description="Short description with hashtags")
    instagram_caption: str = Field(description="Instagram Reels caption + hashtags")
    facebook_caption: str = Field(description="Facebook Reels caption + hashtags")
    tiktok_caption: str = Field(description="TikTok caption + trending/relevant hashtags")
    hashtags: list[str] = Field(default_factory=list)


class ShortScriptPlan(BaseModel):
    title: str = Field(description="Short internal title for the video project")
    slug: str = Field(description="Short lowercase ASCII slug (letters, numbers, hyphens)")
    language: Literal["ar-levantine", "en"] = "ar-levantine"
    hook_banner: str = Field(
        description="Very short punchy hook (2-4 words) displayed at the top of the video in bold orange/yellow"
    )
    full_script: str = Field(description="Complete voiceover script joined smoothly")
    characters: list[CharacterSpec] = Field(default_factory=list)
    scenes: list[SceneSpec] = Field(default_factory=list)
    platform_copy: PlatformCopy
