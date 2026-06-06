"""Stage 4: Per-chapter scene conversion.

Converts novel paragraphs into script beats (ACTION, DIALOGUE,
VISUAL_CUE, PARENTHETICAL). Uses character profiles and setting
library as anchor data for consistency.

For long novels, chapters can be processed in parallel.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from novel2script.llm.provider import LLMProvider
from novel2script.models.character import CharacterProfile
from novel2script.models.novel import Chapter
from novel2script.models.script import Scene
from novel2script.models.setting import Setting, SettingLibrary
from novel2script.prompts.scene_conversion import (
    SCENE_CONVERSION_PROMPT,
    SCENE_CONVERSION_SYSTEM,
)

logger = logging.getLogger(__name__)


def _build_characters_context(
    chapter_text: str,
    character_profiles: dict[str, CharacterProfile],
) -> str:
    """Build character context for a chapter's conversion.

    Only includes characters that actually appear in this chapter,
    to save context window space.

    Args:
        chapter_text: The chapter's text content.
        character_profiles: All available character profiles.

    Returns:
        Formatted string with relevant character info.
    """
    relevant = []
    for char_id, profile in character_profiles.items():
        # Check if character name appears in chapter
        search_terms = [profile.name] + profile.aliases
        if any(term in chapter_text for term in search_terms):
            relevant.append(
                f"""
角色ID: {char_id}
姓名: {profile.name}
别名: {', '.join(profile.aliases) if profile.aliases else '无'}
性格: {'、'.join(profile.personality.traits) if profile.personality.traits else '未知'}
说话方式: {profile.speech.pattern or '未知'}
口头禅: {', '.join(profile.speech.catchphrases) if profile.speech.catchphrases else '无'}
外貌: {profile.physical.appearance or '未描述'}
"""
            )

    if not relevant:
        return "本章无已知主要角色在场。"

    return "\n---\n".join(relevant)


def _find_setting_for_text(
    text: str,
    setting_library: SettingLibrary,
) -> Optional[str]:
    """Find the most likely setting for a section of text.

    Simple heuristic: check if any setting name appears in the text.

    Args:
        text: Section text.
        setting_library: All known settings.

    Returns:
        Setting ID or None.
    """
    for setting_id, setting in setting_library.settings.items():
        if setting.name in text:
            return setting_id
    return None


def _build_slugline(
    setting: Optional[Setting] = None,
    setting_name: str = "未知场景",
) -> str:
    """Build a scene heading/slugline from a setting.

    Args:
        setting: Optional Setting model object.
        setting_name: Fallback setting name if setting is None.

    Returns:
        Formatted slugline string like "INT. 王府大厅 - 日".
    """
    if setting is None:
        return f"INT. {setting_name} - 日"

    scene_type = setting.type or "INT"
    time_str = setting.time_period or "日"
    return f"{scene_type}. {setting.name} - {time_str}"


def convert_chapter(
    chapter: Chapter,
    character_profiles: dict[str, CharacterProfile],
    setting_library: SettingLibrary,
    plot_context: dict[str, Any],
    previous_scene_summary: str,
    llm: LLMProvider,
    max_chunk_size: int = 4000,
) -> list[dict[str, Any]]:
    """Convert a single chapter into script scenes.

    Splits the chapter into manageable chunks, converts each chunk,
    and returns the combined scene beats.

    Args:
        chapter: Chapter to convert.
        character_profiles: All character profiles.
        setting_library: All settings.
        plot_context: Plot analysis from Stage 3.
        previous_scene_summary: Summary of the previous scene.
        llm: LLM provider.
        max_chunk_size: Max characters per AI call.

    Returns:
        List of scene dicts (not yet Scene models).
    """
    # Get plot context for this chapter
    pacing = plot_context.get("pacing_curve", [])
    chapter_pacing = None
    if pacing and chapter.index <= len(pacing):
        chapter_pacing = pacing[chapter.index - 1]

    plot_context_str = f"第{chapter.index}章，紧张度: {chapter_pacing or '未知'}"

    # Build character context
    characters_context = _build_characters_context(chapter.content, character_profiles)

    # Find likely setting
    setting_id = _find_setting_for_text(chapter.content, setting_library)
    if setting_id and setting_id in setting_library.settings:
        setting = setting_library.settings[setting_id]
        setting_name = setting.name
        setting_type = setting.type or "INT"
        setting_description = setting.description or "未详细描述"
    else:
        setting_name = "未知场景"
        setting_type = "INT"
        setting_description = "场景未识别"

    # Split chapter content into workable chunks
    paragraphs = chapter.content.split("\n\n")
    chunks = []
    current = ""
    for para in paragraphs:
        if len(current) + len(para) > max_chunk_size and current:
            chunks.append(current)
            current = para
        else:
            current = current + "\n\n" + para if current else para
    if current:
        chunks.append(current)

    logger.info("Chapter %d: %d chunks to convert", chapter.index, len(chunks))

    all_beats = []
    scene_counter = 0

    for chunk_idx, chunk in enumerate(chunks):
        logger.debug("Converting chunk %d/%d (%d chars)", chunk_idx + 1, len(chunks), len(chunk))

        try:
            prompt = SCENE_CONVERSION_PROMPT.format(
                setting_name=setting_name,
                setting_type=setting_type,
                setting_description=setting_description,
                characters_context=characters_context,
                previous_scene_summary=previous_scene_summary,
                plot_context=plot_context_str,
                novel_text=chunk,
            )

            result = llm.complete_json(prompt, system_prompt=SCENE_CONVERSION_SYSTEM)

            chunk_beats = result.get("beats", [])
            characters_present = result.get("characters_present", [])

            # Add source tracing
            for beat in chunk_beats:
                if "source" not in beat:
                    beat["source"] = {
                        "source_reference": f"第{chapter.index}章",
                        "adaptation_note": "AI 转换",
                    }

            all_beats.append({
                "beats": chunk_beats,
                "characters_present": characters_present,
                "setting_id": setting_id,
                "setting_name": setting_name,
                "chunk_index": chunk_idx,
            })

            scene_counter += 1

        except Exception as e:
            logger.error("Chunk %d conversion failed: %s", chunk_idx + 1, e)
            continue

    return all_beats


def run_stage4(
    chapters: list[Chapter],
    character_profiles: dict[str, CharacterProfile],
    setting_library: SettingLibrary,
    plot_analysis: dict[str, Any],
    llm: LLMProvider,
    config: Optional[dict[str, Any]] = None,
    start_chapter: int = 0,
    existing_episodes: Optional[list[Any]] = None,
) -> dict[str, Any]:
    """Run Stage 4: Per-chapter scene conversion.

    Args:
        chapters: Chapter list from Stage 1.
        character_profiles: Character profiles from Stage 2.
        setting_library: Setting library from Stage 3.
        plot_analysis: Plot analysis from Stage 3.
        llm: LLM provider.
        config: Pipeline configuration.
        start_chapter: If > 0, skip chapters before this index.
        existing_episodes: Previously generated episodes (for continuity).
    """
    config = config or {}
    conv_config = config.get("pipeline", {}).get("conversion", {})

    all_scenes: list[Scene] = []
    scene_number = 0
    previous_summary = "故事开始"

    # In incremental mode, get continuity from last existing scene
    if start_chapter > 0 and existing_episodes:
        last_ep = existing_episodes[-1]
        if last_ep.scenes:
            last_scene = last_ep.scenes[-1]
            scene_number = last_scene.scene_number
            if last_scene.beats:
                last_beat = last_scene.beats[-1]
                previous_summary = last_beat.get("description", last_beat.get("line", ""))

    chapters_to_process = chapters[start_chapter:]
    if start_chapter > 0:
        logger.info("Skipping chapters 1-%d, starting from chapter %d", start_chapter, start_chapter + 1)

    for i, chapter in enumerate(chapters_to_process):
        logger.info("=== Converting Chapter %d/%d: %s ===",
                     i + 1, len(chapters), chapter.title or "(untitled)")

        scene_chunks = convert_chapter(
            chapter=chapter,
            character_profiles=character_profiles,
            setting_library=setting_library,
            plot_context=plot_analysis,
            previous_scene_summary=previous_summary,
            llm=llm,
        )

        # Create Scene models from chunks
        for chunk in scene_chunks:
            scene_number += 1
            scene = Scene(
                scene_id=f"ch{chapter.index}_sc{chunk['chunk_index'] + 1}",
                scene_number=scene_number,
                setting_id=chunk.get("setting_id") or "unknown",
                setting_name=chunk.get("setting_name", "未知场景"),
                heading=_build_slugline(
                    setting=setting_library.settings.get(chunk.get("setting_id", "")),
                    setting_name=chunk.get("setting_name", "未知场景"),
                ),
                characters_present=chunk.get("characters_present", []),
                beats=chunk.get("beats", []),
                estimated_duration_sec=len(chunk.get("beats", [])) * 30,  # ~30s per beat
                source_chapter=chapter.index,
                source_paragraphs=[],
            )
            all_scenes.append(scene)

        # Update summary for next chapter
        if scene_chunks:
            last_chunk = scene_chunks[-1]
            beats = last_chunk.get("beats", [])
            if beats:
                last_beat = beats[-1]
                previous_summary = last_beat.get("description", last_beat.get("line", ""))

        logger.info("Chapter %d converted: %d scenes", chapter.index, len(scene_chunks))

    logger.info("Total scenes converted: %d", len(all_scenes))

    return {"scenes": all_scenes}
