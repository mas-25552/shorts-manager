from __future__ import annotations

from src.models import ShortScriptPlan


def format_flow_pack_markdown(plan: ShortScriptPlan) -> str:
    """Format character bible + Nano Banana prompts + Google Flow (Veo) scene prompts."""
    lines: list[str] = [
        f"# {plan.title} — Google Flow & Nano Banana Pack",
        "",
        f"**Top Hook Banner:** {plan.hook_banner}",
        f"**Language:** {plan.language}",
        "",
        "## 1. Characters (Use Nano Banana first for consistency)",
        "Generate each character once using the prompt below, then attach that image as an **Ingredient / Reference** in Google Flow so the character stays identical across all scenes.",
        "",
    ]

    for ch in plan.characters:
        lines.extend(
            [
                f"### {ch.name} ({ch.role})",
                f"- **Visual Spec:** {ch.visual_description}",
                "- **Nano Banana Prompt:**",
                "```text",
                ch.nano_banana_prompt.strip(),
                "```",
                "",
            ]
        )

    lines.extend(
        [
            "## 2. Google Flow (Veo) Scene Prompts (9:16 Vertical)",
            "Copy each prompt into Google Flow, generate a **5–8s vertical clip**, download the MP4, and upload it in **Gate 2** of the chat.",
            "",
        ]
    )

    for sc in plan.scenes:
        lines.extend(
            [
                f"### Scene {sc.scene_number} (~{sc.duration_seconds:.0f}s)",
                f"- **Narration:** {sc.narration_text}",
                f"- **Visual Action:** {sc.visual_summary}",
                "- **Google Flow Prompt:**",
                "```text",
                sc.flow_prompt.strip(),
                "```",
                "",
            ]
        )

    return "\n".join(lines).strip() + "\n"
