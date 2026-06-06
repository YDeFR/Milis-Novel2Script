"""Stage 7: YAML serialization.

Serializes the complete script output into YAML format, including:
- metadata, character_roster, settings, episodes, production_notes
- Individual character profile YAML files
- Typo report and validation report (if available)
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

import yaml

from novel2script.models.character import CharacterProfile, CharacterRoster
from novel2script.models.script import Episode
from novel2script.models.setting import SettingLibrary
from novel2script.utils.io import ensure_dir, write_text, write_yaml

logger = logging.getLogger(__name__)


def serialize_character_profiles(
    profiles: dict[str, CharacterProfile],
    output_dir: str,
) -> list[str]:
    """Write individual character profile files.

    Args:
        profiles: Dict of character_id -> CharacterProfile.
        output_dir: Base output directory.

    Returns:
        List of written file paths.
    """
    profiles_dir = ensure_dir(Path(output_dir) / "character_profiles")
    written = []

    for char_id, profile in profiles.items():
        filepath = profiles_dir / f"{char_id}.yaml"
        data = profile.model_dump(by_alias=True, exclude_none=False)
        write_yaml(str(filepath), data)
        written.append(str(filepath))
        logger.debug("Wrote profile: %s", filepath)

    logger.info("Wrote %d character profiles to %s", len(written), profiles_dir)
    return written


def serialize_character_roster(
    roster: CharacterRoster,
    output_dir: str,
) -> str:
    """Write the character roster index.

    Args:
        roster: CharacterRoster model.
        output_dir: Output directory.

    Returns:
        Written file path.
    """
    filepath = Path(output_dir) / "character_roster.yaml"
    data = roster.model_dump(exclude_none=True)
    write_yaml(str(filepath), data)
    logger.info("Wrote character roster to %s", filepath)
    return str(filepath)


def serialize_settings(
    setting_library: SettingLibrary,
    output_dir: str,
) -> str:
    """Write the setting library.

    Args:
        setting_library: SettingLibrary model.
        output_dir: Output directory.

    Returns:
        Written file path.
    """
    filepath = Path(output_dir) / "settings.yaml"
    data = setting_library.model_dump(exclude_none=True)
    write_yaml(str(filepath), data)
    logger.info("Wrote settings to %s", filepath)
    return str(filepath)


def _beat_to_dict(beat: dict) -> dict:
    """Convert a beat dict to a serialization-friendly format."""
    # Beats are already dicts; just ensure they are clean
    return {k: v for k, v in beat.items() if v is not None}


def _scene_to_dict(scene: dict) -> dict:
    """Convert a scene to serialization format."""
    return {
        "scene_id": scene.get("scene_id", ""),
        "scene_number": scene.get("scene_number", 0),
        "setting_id": scene.get("setting_id", ""),
        "setting_name": scene.get("setting_name", ""),
        "heading": scene.get("heading", ""),
        "characters_present": scene.get("characters_present", []),
        "beats": [_beat_to_dict(b) for b in scene.get("beats", [])],
        "estimated_duration_sec": scene.get("estimated_duration_sec", 0),
        "source_chapter": scene.get("source_chapter", 0),
    }


def serialize_script(
    metadata: dict[str, Any],
    character_roster: Any,
    settings: Any,
    episodes: list[Episode],
    output_dir: str,
    validation_report: Optional[dict[str, Any]] = None,
    typo_report: Optional[Any] = None,
) -> str:
    """Serialize the complete script to YAML.

    Args:
        metadata: Script metadata.
        character_roster: Character roster.
        settings: Setting library.
        episodes: Episode list.
        output_dir: Output directory.
        validation_report: Optional validation report.
        typo_report: Optional typo report.

    Returns:
        Path to the written script file.
    """
    filepath = Path(output_dir) / "script.yaml"

    # Convert episodes to serializable dicts
    episodes_data = []
    for ep in episodes:
        scenes_data = []
        for scene in ep.scenes:
            if hasattr(scene, "model_dump"):
                scene_dict = scene.model_dump(exclude_none=False)
            else:
                scene_dict = _scene_to_dict(scene)
            scenes_data.append(scene_dict)

        episodes_data.append({
            "episode_number": ep.episode_number if hasattr(ep, "episode_number") else ep.get("episode_number", 0),
            "title": ep.title if hasattr(ep, "title") else ep.get("title"),
            "logline": ep.logline if hasattr(ep, "logline") else ep.get("logline"),
            "scenes": scenes_data,
            "estimated_duration_sec": ep.estimated_duration_sec if hasattr(ep, "estimated_duration_sec") else ep.get("estimated_duration_sec", 0),
        })

    # Build production notes
    total_scenes = sum(
        len(ep.scenes if hasattr(ep, "scenes") else ep.get("scenes", []))
        for ep in episodes
    )
    total_duration = sum(
        ep.estimated_duration_sec if hasattr(ep, "estimated_duration_sec") else ep.get("estimated_duration_sec", 0)
        for ep in episodes
    )
    total_duration_min = total_duration // 60

    # Count unique characters
    all_chars = set()
    for ep in episodes:
        for scene in ep.scenes:
            if hasattr(scene, "characters_present"):
                all_chars.update(scene.characters_present)
            else:
                all_chars.update(scene.get("characters_present", []))

    # Count unique settings
    all_settings = set()
    for ep in episodes:
        for scene in ep.scenes:
            sid = scene.setting_id if hasattr(scene, "setting_id") else scene.get("setting_id", "")
            if sid:
                all_settings.add(sid)

    production_notes = {
        "estimated_total_duration_min": total_duration_min,
        "estimated_budget_tier": _estimate_budget_tier(len(all_chars), len(all_settings), total_scenes),
        "actor_count": len(all_chars),
        "location_count": len(all_settings),
        "vfx_complexity": _estimate_vfx_complexity(episodes),
        "producibility_score": _calculate_producibility_score(
            actors=len(all_chars),
            locations=len(all_settings),
            duration_min=total_duration_min,
            episodes=len(episodes),
        ),
        "notes": [
            f"Total estimated duration: {total_duration_min} minutes",
            f"Actors needed: {len(all_chars)}",
            f"Locations: {len(all_settings)}",
            f"Episodes: {len(episodes)} ({total_scenes} scenes)",
        ],
    }

    # Build character roster data for inline inclusion
    roster_data = None
    if hasattr(character_roster, "model_dump"):
        roster_data = character_roster.model_dump(exclude_none=True)
    elif isinstance(character_roster, dict):
        roster_data = character_roster

    # Build settings data
    settings_data = None
    if hasattr(settings, "model_dump"):
        settings_data = settings.model_dump(exclude_none=True)
    elif isinstance(settings, dict):
        settings_data = settings

    document = {
        "metadata": metadata,
        "character_roster": roster_data,
        "settings": settings_data,
        "episodes": episodes_data,
        "production_notes": production_notes,
    }

    if validation_report:
        document["validation_report"] = validation_report

    write_yaml(str(filepath), document)
    logger.info("Wrote script to %s", filepath)
    return str(filepath)


def _estimate_budget_tier(actors: int, locations: int, scenes: int) -> str:
    """Estimate budget tier based on production complexity."""
    if actors <= 5 and locations <= 3 and scenes <= 20:
        return "low"
    elif actors <= 15 and locations <= 8 and scenes <= 50:
        return "medium"
    else:
        return "high"


def _estimate_vfx_complexity(episodes: list[Episode]) -> str:
    """Estimate VFX complexity based on visual cue beats."""
    vfx_count = 0
    for ep in episodes:
        for scene in ep.scenes:
            beats = scene.beats if hasattr(scene, "beats") else scene.get("beats", [])
            for beat in beats:
                if isinstance(beat, dict) and beat.get("type") == "VISUAL_CUE":
                    vfx_count += 1

    if vfx_count <= 3:
        return "none"
    elif vfx_count <= 10:
        return "low"
    elif vfx_count <= 30:
        return "medium"
    else:
        return "high"


def _calculate_producibility_score(
    actors: int,
    locations: int,
    duration_min: int,
    episodes: int,
) -> int:
    """Calculate a producibility score (1-10).

    Higher = easier to produce (fewer actors, fewer locations, shorter).
    """
    score = 10

    # Penalize for many actors
    if actors > 15:
        score -= 3
    elif actors > 8:
        score -= 1

    # Penalize for many locations
    if locations > 10:
        score -= 3
    elif locations > 5:
        score -= 1

    # Penalize for long duration
    if duration_min > 180:
        score -= 3
    elif duration_min > 90:
        score -= 1

    # Penalize for many episodes
    if episodes > 20:
        score -= 2
    elif episodes > 10:
        score -= 1

    return max(1, min(10, score))


def serialize_reports(
    output_dir: str,
    typo_report: Optional[Any] = None,
    validation_report: Optional[dict[str, Any]] = None,
    name_validation_report: Optional[Any] = None,
) -> list[str]:
    """Write ancillary reports.

    Args:
        output_dir: Output directory.
        typo_report: TypoReport from Stage 0.
        validation_report: Validation report from Stage 5.
        name_validation_report: NameValidationReport from Stage 2.

    Returns:
        List of written file paths.
    """
    written = []

    if typo_report and hasattr(typo_report, "model_dump"):
        fp = str(Path(output_dir) / "typo_report.yaml")
        write_yaml(fp, typo_report.model_dump(exclude_none=True))
        written.append(fp)

    if validation_report:
        fp = str(Path(output_dir) / "validation_report.yaml")
        write_yaml(fp, validation_report)
        written.append(fp)

    if name_validation_report and hasattr(name_validation_report, "model_dump"):
        fp = str(Path(output_dir) / "name_validation_report.yaml")
        write_yaml(fp, name_validation_report.model_dump(exclude_none=True))
        written.append(fp)

    if written:
        logger.info("Wrote %d report(s)", len(written))

    return written


def run_stage7(
    metadata: dict[str, Any],
    character_roster: Any,
    character_profiles: dict[str, CharacterProfile],
    setting_library: Any,
    episodes: list[Episode],
    output_dir: str,
    config: dict[str, Any] | None = None,
    validation_report: Optional[dict[str, Any]] = None,
    typo_report: Optional[Any] = None,
    name_validation_report: Optional[Any] = None,
) -> dict[str, Any]:
    """Run Stage 7: Full YAML serialization.

    Args:
        metadata: Script metadata.
        character_roster: Character roster.
        character_profiles: Individual character profiles.
        setting_library: Setting library.
        episodes: Episode list.
        output_dir: Output directory.
        config: Pipeline configuration.
        validation_report: Validation report.
        typo_report: Typo report.
        name_validation_report: Name validation report.

    Returns:
        Dict with output file paths.
    """
    config = config or {}
    out_dir = ensure_dir(output_dir)

    output_files = {}

    # 1. Character profiles (individual files)
    if character_profiles:
        output_files["character_profiles"] = serialize_character_profiles(
            character_profiles, str(out_dir)
        )

    # 2. Character roster
    if character_roster:
        output_files["character_roster"] = serialize_character_roster(
            character_roster, str(out_dir)
        )

    # 3. Settings
    if setting_library:
        output_files["settings"] = serialize_settings(setting_library, str(out_dir))

    # 4. Main script
    output_files["script"] = serialize_script(
        metadata=metadata,
        character_roster=character_roster,
        settings=setting_library,
        episodes=episodes,
        output_dir=str(out_dir),
        validation_report=validation_report,
        typo_report=typo_report,
    )

    # 5. Reports
    output_files["reports"] = serialize_reports(
        str(out_dir),
        typo_report=typo_report,
        validation_report=validation_report,
        name_validation_report=name_validation_report,
    )

    logger.info("All outputs written to %s", out_dir)

    return {"output_dir": str(out_dir), "output_files": output_files}
