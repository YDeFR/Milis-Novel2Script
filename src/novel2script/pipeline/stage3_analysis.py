"""Stage 3: Setting extraction and plot analysis.

Extracts all important locations/settings from the novel and
analyzes the overall plot structure, including:
- Setting identification and characterization
- Main plot line and subplot identification
- Key turning points and climax
- Pacing analysis per chapter
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from novel2script.llm.provider import LLMProvider
from novel2script.models.novel import Chapter
from novel2script.models.setting import Setting, SettingLibrary
from novel2script.prompts.setting_extraction import (
    PLOT_ANALYSIS_PROMPT,
    PLOT_ANALYSIS_SYSTEM,
    SETTING_EXTRACTION_PROMPT,
    SETTING_EXTRACTION_SYSTEM,
)

logger = logging.getLogger(__name__)


def extract_settings(
    text: str,
    llm: LLMProvider,
) -> dict[str, Setting]:
    """Extract all settings/locations from the novel.

    Args:
        text: Full novel text (or chapter summaries for long novels).
        llm: LLM provider.

    Returns:
        Dict of setting_id -> Setting.
    """
    # For long texts, use a summary-based approach
    context_text = text
    if len(text) > 30000:
        logger.info("Long text for setting extraction, using first 30k chars")
        context_text = text[:30000]

    prompt = SETTING_EXTRACTION_PROMPT.format(text=context_text)

    try:
        result = llm.complete_json(prompt, system_prompt=SETTING_EXTRACTION_SYSTEM)
        settings_data = result.get("settings", [])
    except Exception as e:
        logger.error("Setting extraction failed: %s", e)
        return {}

    settings = {}
    for s in settings_data:
        setting_id = _name_to_setting_id(s.get("name", f"setting_{len(settings)}"))
        setting = Setting(
            setting_id=setting_id,
            name=s.get("name", "Unknown Location"),
            type=s.get("type"),
            location=s.get("location"),
            time_period=s.get("time_period"),
            description=s.get("description"),
            mood=s.get("mood"),
            chapters_used=s.get("chapters_used", []),
        )
        settings[setting_id] = setting

    logger.info("Extracted %d settings", len(settings))
    return settings


def analyze_plot(
    text: str,
    chapters: list[Chapter],
    llm: LLMProvider,
) -> dict[str, Any]:
    """Analyze the novel's plot structure.

    Identifies:
    - Main plot line and subplots
    - Key turning points
    - Climax position
    - Chapter-by-chapter pacing curve
    - Three/four/five-act structure identification

    Args:
        text: Full novel text.
        chapters: Chapter list.
        llm: LLM provider.

    Returns:
        Plot analysis dict.
    """
    # Build summary text for long novels
    if len(text) > 40000:
        logger.info("Building chapter summaries for plot analysis...")
        summaries = []
        for ch in chapters:
            summaries.append(
                f"第{ch.index}章 {ch.title or ''}: {ch.content[:500]}..."
            )
        analysis_text = "\n\n".join(summaries)
    else:
        analysis_text = text

    prompt = PLOT_ANALYSIS_PROMPT.format(text=analysis_text[:30000])

    try:
        result = llm.complete_json(prompt, system_prompt=PLOT_ANALYSIS_SYSTEM)
        logger.info("Plot analysis complete")
        return result
    except Exception as e:
        logger.error("Plot analysis failed: %s", e)
        return {
            "main_plot": "Unknown",
            "subplots": [],
            "key_turning_points": [],
            "pacing_curve": [],
            "climax_chapter": None,
            "structure_type": "未知",
        }


def _name_to_setting_id(name: str) -> str:
    """Convert a setting name to an ID."""
    import re
    safe = re.sub(r"[^\w\u4e00-\u9fff]", "_", name.lower())
    return f"setting_{safe}" if safe else f"setting_{hash(name) % 10000}"


def run_stage3(
    novel_text: str,
    chapters: list[Chapter],
    llm: LLMProvider,
    config: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Run Stage 3: Setting extraction and plot analysis.

    Args:
        novel_text: Full cleaned novel text.
        chapters: Chapter list from Stage 1.
        llm: LLM provider.
        config: Pipeline configuration.

    Returns:
        Dict with setting_library and plot_analysis.
    """
    config = config or {}

    logger.info("=== Stage 3.1: Setting Extraction ===")
    settings = extract_settings(novel_text, llm)
    setting_library = SettingLibrary(settings=settings)

    logger.info("=== Stage 3.2: Plot Analysis ===")
    plot_analysis = analyze_plot(novel_text, chapters, llm)

    return {
        "setting_library": setting_library,
        "plot_analysis": plot_analysis,
    }
