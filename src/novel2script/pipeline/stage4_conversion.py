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


def _build_name_to_id_map(
    character_profiles: dict[str, CharacterProfile],
) -> dict[str, str]:
    """Build a mapping from character names/aliases to character_id.

    Args:
        character_profiles: All character profiles.

    Returns:
        Dict mapping display names to character_id.
    """
    name_to_id: dict[str, str] = {}
    for char_id, profile in character_profiles.items():
        name_to_id[profile.name] = char_id
        for alias in profile.aliases:
            name_to_id[alias] = char_id
    return name_to_id


def _normalize_beats(
    beats: list[dict[str, Any]],
    character_profiles: dict[str, CharacterProfile],
    name_to_id: Optional[dict[str, str]] = None,
    counter: Optional[dict[str, int]] = None,
    unknown_chars: Optional[dict[str, str]] = None,
) -> list[dict[str, Any]]:
    """Normalize LLM output beats to match schema field names.

    Handles:
    - speaker -> character_name mapping
    - content -> description (ACTION/VISUAL_CUE) or line (DIALOGUE)
    - character_name -> character_id resolution from profiles
    - Unmatched characters get minor_char_N ids with shared counter

    Args:
        beats: Raw beats from LLM output.
        character_profiles: All character profiles for name resolution.
        name_to_id: Pre-built name->id mapping (optional, built if not given).
        counter: Shared minor_char counter dict {"value": int}.
        unknown_chars: Shared dict to record {original_name: assigned_minor_id}.

    Returns:
        Normalized beats list.
    """
    if name_to_id is None:
        name_to_id = _build_name_to_id_map(character_profiles)
    if counter is None:
        counter = {"value": 0}
    if unknown_chars is None:
        unknown_chars = {}

    normalized = []

    for beat in beats:
        beat = dict(beat)  # don't mutate original
        beat_type = beat.get("type", "ACTION")

        # Map speaker -> character_name
        if "speaker" in beat and "character_name" not in beat:
            beat["character_name"] = beat.pop("speaker")

        # Map content -> schema field based on beat type
        if "content" in beat:
            content = beat.pop("content")
            if beat_type == "DIALOGUE":
                if "line" not in beat:
                    beat["line"] = content
            elif beat_type in ("ACTION", "VISUAL_CUE"):
                if "description" not in beat:
                    beat["description"] = content
            elif beat_type == "INNER_MONOLOGUE":
                if "thought" not in beat:
                    beat["thought"] = content
            elif beat_type == "PARENTHETICAL":
                if "direction" not in beat:
                    beat["direction"] = content

        # Extract cue_type from description for VISUAL_CUE beats
        if beat_type == "VISUAL_CUE" and "cue_type" not in beat:
            desc = beat.get("description", "")
            cue_types = ["CLOSE_UP", "EXTREME_CLOSE_UP", "MEDIUM_SHOT", "WIDE", "POV",
                         "INSERT", "MATCH_CUT", "CUTAWAY", "MONTAGE", "SPLIT_SCREEN",
                         "AERIAL", "LOW_ANGLE", "HIGH_ANGLE", "DUTCH_ANGLE",
                         "OVER_THE_SHOULDER", "TRACKING", "PAN", "ZOOM"]
            for ct in cue_types:
                # Check if description starts with or contains "CUETYPE - " or "CUETYPE: "
                if desc.upper().startswith(ct) or desc.upper().startswith(ct.replace("_", " ")):
                    beat["cue_type"] = ct
                    # Extract description after the prefix
                    for sep in [" - ", ": ", " "]:
                        if desc.startswith(ct + sep):
                            beat["description"] = desc[len(ct + sep):]
                            break
                        if desc.upper().startswith(ct.upper() + sep):
                            beat["description"] = desc[len(ct + sep):]
                            break
                    break
            if "cue_type" not in beat:
                beat["cue_type"] = "VISUAL"

        # Resolve character_name -> character_id
        char_name = beat.get("character_name", "")
        if char_name and "character_id" not in beat:
            char_id = name_to_id.get(char_name)
            if not char_id:
                # Try partial matching
                for name, cid in name_to_id.items():
                    if name in char_name or char_name in name:
                        char_id = cid
                        break
            if not char_id:
                char_id = f"minor_char_{counter['value']}"
                unknown_chars[char_name] = char_id
                counter["value"] += 1
            beat["character_id"] = char_id

        normalized.append(beat)

    return normalized


def _normalize_characters_present(
    characters_present: list[str],
    name_to_id: dict[str, str],
    counter: Optional[dict[str, int]] = None,
    unknown_chars: Optional[dict[str, str]] = None,
) -> list[str]:
    """Normalize character names in characters_present to character_id.

    Args:
        characters_present: List of character names/descriptions from LLM.
        name_to_id: Mapping from names to character_id.
        counter: Shared minor_char counter dict {"value": int}.
        unknown_chars: Shared dict to record {original_name: assigned_minor_id}.

    Returns:
        List of character_id strings.
    """
    if counter is None:
        counter = {"value": 0}
    if unknown_chars is None:
        unknown_chars = {}

    resolved = []
    for name in characters_present:
        char_id = name_to_id.get(name)
        if not char_id:
            # Try partial matching
            for known_name, cid in name_to_id.items():
                if known_name in name or name in known_name:
                    char_id = cid
                    break
        if not char_id:
            char_id = f"minor_char_{counter['value']}"
            unknown_chars[name] = char_id
            counter["value"] += 1
        if char_id not in resolved:
            resolved.append(char_id)
    return resolved


def _build_candidate_settings_context(
    setting_library: SettingLibrary,
) -> str:
    """Build a candidate settings list for the LLM to choose from.

    Args:
        setting_library: All known settings.

    Returns:
        Formatted string listing setting_id, name, and description.
    """
    if not setting_library.settings:
        return "无已知场景可用。"

    lines = []
    for setting_id, setting in setting_library.settings.items():
        desc = setting.description or "无描述"
        stype = setting.type or "INT"
        lines.append(
            f"- {setting_id}: {setting.name} ({stype}) - {desc}"
        )
    return "\n".join(lines)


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
    failure_threshold: float = 0.3,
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
        failure_threshold: Max fraction of chunks allowed to fail (default 0.3).

    Returns:
        List of scene dicts (not yet Scene models).

    Raises:
        RuntimeError: If fraction of failed chunks exceeds failure_threshold.
    """
    # Get plot context for this chapter
    pacing = plot_context.get("pacing_curve", [])
    chapter_pacing = None
    if pacing and chapter.index <= len(pacing):
        chapter_pacing = pacing[chapter.index - 1]

    plot_context_str = f"第{chapter.index}章，紧张度: {chapter_pacing or '未知'}"

    # Build character context
    characters_context = _build_characters_context(chapter.content, character_profiles)

    # Build name-to-id mapping for normalization
    name_to_id = _build_name_to_id_map(character_profiles)

    # Shared counter and unknown_chars for consistent minor_char numbering
    # across all chunks in this chapter
    counter: dict[str, int] = {"value": 0}
    unknown_chars: dict[str, str] = {}

    # Build candidate settings for LLM selection
    candidate_settings = _build_candidate_settings_context(setting_library)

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
    failed_chunks = 0

    for chunk_idx, chunk in enumerate(chunks):
        logger.debug("Converting chunk %d/%d (%d chars)", chunk_idx + 1, len(chunks), len(chunk))

        try:
            prompt = SCENE_CONVERSION_PROMPT.format(
                candidate_settings=candidate_settings,
                characters_context=characters_context,
                previous_scene_summary=previous_scene_summary,
                plot_context=plot_context_str,
                novel_text=chunk,
            )

            result = llm.complete_json(prompt, system_prompt=SCENE_CONVERSION_SYSTEM)

            chunk_beats = result.get("beats", [])
            characters_present = result.get("characters_present", [])
            llm_setting_id = result.get("setting_id")

            # Normalize beats: field mapping + character_id resolution
            chunk_beats = _normalize_beats(chunk_beats, character_profiles, name_to_id, counter, unknown_chars)

            # Normalize characters_present: names -> character_id
            characters_present = _normalize_characters_present(characters_present, name_to_id, counter, unknown_chars)

            # Resolve setting: prefer LLM choice, fall back to None
            setting_id = None
            setting_name = "未知场景"
            if llm_setting_id and llm_setting_id in setting_library.settings:
                setting_id = llm_setting_id
                setting_name = setting_library.settings[llm_setting_id].name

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
                "unknown_characters": dict(unknown_chars),
            })

        except Exception as e:
            logger.error("Chunk %d conversion failed: %s", chunk_idx + 1, e)
            failed_chunks += 1
            continue

    # Check failure threshold
    if chunks and failed_chunks / len(chunks) > failure_threshold:
        msg = (
            f"Chapter {chapter.index}: {failed_chunks}/{len(chunks)} chunks failed "
            f"({failed_chunks / len(chunks):.0%}), exceeding threshold of {failure_threshold:.0%}"
        )
        logger.error(msg)
        raise RuntimeError(msg)

    if failed_chunks > 0:
        logger.warning(
            "Chapter %d: %d/%d chunks failed (within threshold)",
            chapter.index, failed_chunks, len(chunks),
        )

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
    all_unknown_characters: dict[str, str] = {}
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

        # Collect unknown characters from this chapter's chunks
        for chunk in scene_chunks:
            chunk_unknowns = chunk.get("unknown_characters", {})
            all_unknown_characters.update(chunk_unknowns)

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

    logger.info("Total scenes converted: %d, unknown characters: %d", len(all_scenes), len(all_unknown_characters))

    return {"scenes": all_scenes, "unknown_characters": all_unknown_characters}
