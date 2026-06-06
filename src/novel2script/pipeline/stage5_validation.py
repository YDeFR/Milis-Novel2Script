"""Stage 5: Cross-validation and consistency checking.

Performs heuristic and AI-based consistency validation on the
converted script scenes:

1. Heuristic checks (fast, rule-based):
   - Character appearance consistency
   - Setting consistency
   - Beat type distribution
   - Source reference completeness

2. AI-based checks (sampled):
   - Dialogue style consistency per character
   - Scene continuity
   - Adaptation quality spot-checking
"""

from __future__ import annotations

import logging
import random
from typing import Any

from novel2script.llm.provider import LLMProvider
from novel2script.models.character import CharacterProfile
from novel2script.models.script import Scene
from novel2script.prompts.consistency_check import (
    CONSISTENCY_CHECK_PROMPT,
    CONSISTENCY_CHECK_SYSTEM,
)

logger = logging.getLogger(__name__)


def heuristic_checks(
    scenes: list[Scene],
    character_profiles: dict[str, CharacterProfile],
) -> list[dict[str, Any]]:
    """Run fast rule-based consistency checks.

    Args:
        scenes: All converted scenes.
        character_profiles: Character profile dict.

    Returns:
        List of issue dicts.
    """
    issues = []

    # Check 1: All referenced character IDs exist in profiles
    known_ids = set(character_profiles.keys())
    for scene in scenes:
        for char_id in scene.characters_present:
            if char_id not in known_ids:
                issues.append({
                    "issue_type": "unknown_character",
                    "severity": "major",
                    "location": f"Scene {scene.scene_id}",
                    "description": f"Character '{char_id}' not found in character profiles",
                    "suggestion": "Add character to roster or fix character_id reference",
                })

    # Check 2: Source reference completeness
    for scene in scenes:
        beats_without_source = 0
        for beat in scene.beats:
            if not beat.get("source"):
                beats_without_source += 1
        if beats_without_source > 0:
            issues.append({
                "issue_type": "missing_source_reference",
                "severity": "minor",
                "location": f"Scene {scene.scene_id}",
                "description": f"{beats_without_source} beats without source_reference",
                "suggestion": "Add source_reference to all beats for traceability",
            })

    # Check 3: Beat type distribution sanity
    for scene in scenes:
        beat_types = {}
        for beat in scene.beats:
            bt = beat.get("type", "UNKNOWN")
            beat_types[bt] = beat_types.get(bt, 0) + 1

        action_count = beat_types.get("ACTION", 0)
        dialogue_count = beat_types.get("DIALOGUE", 0)

        # Heuristic: a scene should have a mix of action and dialogue
        total = action_count + dialogue_count
        if total > 10:
            if action_count == 0:
                issues.append({
                    "issue_type": "no_action_beats",
                    "severity": "minor",
                    "location": f"Scene {scene.scene_id}",
                    "description": "Scene has dialogue but no ACTION beats",
                    "suggestion": "Add visual descriptions between dialogue",
                })
            if dialogue_count == 0 and total > 5:
                issues.append({
                    "issue_type": "no_dialogue_beats",
                    "severity": "minor",
                    "location": f"Scene {scene.scene_id}",
                    "description": "Scene has many ACTION beats but no dialogue",
                    "suggestion": "Consider if characters should be speaking",
                })

    # Check 4: Empty scenes
    for scene in scenes:
        if not scene.beats:
            issues.append({
                "issue_type": "empty_scene",
                "severity": "major",
                "location": f"Scene {scene.scene_id}",
                "description": "Scene has no beats",
                "suggestion": "Remove empty scene or add content",
            })

    # Check 5: Character usage consistency
    character_scene_count: dict[str, int] = {}
    for scene in scenes:
        for char_id in scene.characters_present:
            character_scene_count[char_id] = character_scene_count.get(char_id, 0) + 1

    for char_id, profile in character_profiles.items():
        if profile.importance >= 4 and character_scene_count.get(char_id, 0) == 0:
            issues.append({
                "issue_type": "major_character_missing",
                "severity": "critical",
                "location": "Overall script",
                "description": f"Major character '{profile.name}' ({char_id}) does not appear in any scene",
                "suggestion": "Verify if character was accidentally omitted during conversion",
            })

    for issue in issues:
        issue["check_type"] = "heuristic"

    return issues


def ai_consistency_check(
    scenes: list[Scene],
    character_profiles: dict[str, CharacterProfile],
    llm: LLMProvider,
    sample_rate: float = 0.2,
) -> list[dict[str, Any]]:
    """Run AI-based consistency checks on a sample of scenes.

    Args:
        scenes: All converted scenes.
        character_profiles: Character profiles.
        llm: LLM provider.
        sample_rate: Fraction of scenes to check (0.0-1.0).

    Returns:
        List of issue dicts from the AI.
    """
    if not scenes:
        return []

    # Sample scenes for AI review
    sample_size = max(1, int(len(scenes) * sample_rate))
    sampled = random.sample(scenes, min(sample_size, len(scenes)))

    logger.info("AI consistency check on %d/%d scenes", len(sampled), len(scenes))

    # Build character summary
    char_summary_parts = []
    for char_id, profile in character_profiles.items():
        char_summary_parts.append(
            f"{char_id} ({profile.name}): "
            f"性格={'、'.join(profile.personality.traits[:3])}, "
            f"说话={profile.speech.pattern or '无特殊'}"
        )
    char_summary = "\n".join(char_summary_parts)

    all_issues = []

    for scene in sampled:
        # Format scene beats as readable text
        scene_text = _format_scene_for_review(scene)

        try:
            prompt = CONSISTENCY_CHECK_PROMPT.format(
                character_profiles_summary=char_summary,
                script_content=scene_text[:6000],
            )
            result = llm.complete_json(prompt, system_prompt=CONSISTENCY_CHECK_SYSTEM)
            scene_issues = result.get("issues", [])
            for issue in scene_issues:
                issue["location"] = f"Scene {scene.scene_id} - {issue.get('location', 'unknown')}"
            for issue in scene_issues:
                issue["check_type"] = "ai"
            all_issues.extend(scene_issues)
        except Exception as e:
            logger.error("AI consistency check failed for scene %s: %s", scene.scene_id, e)

    return all_issues


def _format_scene_for_review(scene: Scene) -> str:
    """Format a scene's beats as readable text for AI review.

    Args:
        scene: Scene to format.

    Returns:
        Formatted scene text.
    """
    lines = [f"场景: {scene.scene_id} | {scene.heading}"]
    lines.append(f"角色: {', '.join(scene.characters_present)}")
    lines.append("---")

    for beat in scene.beats:
        beat_type = beat.get("type", "?")
        if beat_type == "ACTION":
            lines.append(f"[{beat_type}] {beat.get('description', '')}")
        elif beat_type == "DIALOGUE":
            char = beat.get("character_name", beat.get("character_id", "?"))
            parenthetical = f" ({beat.get('parenthetical')})" if beat.get("parenthetical") else ""
            lines.append(f"[{beat_type}] {char}{parenthetical}: {beat.get('line', '')}")
        elif beat_type == "VISUAL_CUE":
            lines.append(f"[{beat_type}] {beat.get('cue_type', '')}: {beat.get('description', '')}")
        elif beat_type == "PARENTHETICAL":
            lines.append(f"[{beat_type}] {beat.get('character_id', '')}: {beat.get('direction', '')}")
        else:
            lines.append(f"[{beat_type}] {beat}")

    return "\n".join(lines)


def run_stage5(
    scenes: list[Scene],
    character_profiles: dict[str, CharacterProfile],
    llm: LLMProvider,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run Stage 5: Cross-validation.

    Args:
        scenes: Converted scenes from Stage 4.
        character_profiles: Character profiles from Stage 2.
        llm: LLM provider.
        config: Pipeline configuration.

    Returns:
        Dict with validation_report containing all issues.
    """
    config = config or {}
    val_config = config.get("pipeline", {}).get("validation", {})
    sample_rate = val_config.get("sample_rate", 0.2)
    run_heuristic = val_config.get("heuristic_checks", True)

    all_issues = []

    # Heuristic checks (fast)
    if run_heuristic:
        logger.info("Running heuristic consistency checks...")
        heuristic_issues = heuristic_checks(scenes, character_profiles)
        all_issues.extend(heuristic_issues)
        logger.info("Heuristic checks: %d issues found", len(heuristic_issues))

    # AI checks (sampled)
    logger.info("Running AI consistency checks (sample_rate=%.2f)...", sample_rate)
    ai_issues = ai_consistency_check(scenes, character_profiles, llm, sample_rate)
    all_issues.extend(ai_issues)
    logger.info("AI checks: %d issues found", len(ai_issues))

    # Categorize
    critical = sum(1 for i in all_issues if i.get("severity") == "critical")
    major = sum(1 for i in all_issues if i.get("severity") == "major")
    minor = sum(1 for i in all_issues if i.get("severity") == "minor")

    logger.info("Validation complete: %d issues (%d critical, %d major, %d minor)",
                 len(all_issues), critical, major, minor)

    return {
        "validation_report": {
            "total_issues": len(all_issues),
            "critical": critical,
            "major": major,
            "minor": minor,
            "issues": all_issues,
            "heuristic_issues": sum(1 for i in all_issues if i.get("check_type") == "heuristic"),
            "ai_issues": sum(1 for i in all_issues if i.get("check_type") == "ai"),
        }
    }
