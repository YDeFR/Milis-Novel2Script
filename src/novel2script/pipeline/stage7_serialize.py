"""Stage 7: YAML serialization.

Serializes the complete script output into YAML format, including:
- metadata, character_roster, settings, episodes, production_notes
- Individual character profile YAML files
- Typo report and validation report (if available)
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

import jsonschema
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


def _validate_against_schema(document: dict[str, Any]) -> None:
    """Validate the output document against script_schema.json before writing.

    Acts as a gate: if validation fails, raises RuntimeError so the bad
    output is never committed to disk.

    Args:
        document: The complete script document dict to validate.

    Raises:
        RuntimeError: If validation errors are found.
    """
    schema_path = Path(__file__).resolve().parent.parent.parent.parent / "schemas" / "script_schema.json"
    if not schema_path.exists():
        logger.warning("Schema file not found at %s, skipping validation", schema_path)
        return

    with open(schema_path, "r", encoding="utf-8") as f:
        schema = json.load(f)

    validator = jsonschema.Draft7Validator(schema)
    errors = list(validator.iter_errors(document))

    if errors:
        for err in errors:
            path = " -> ".join(str(p) for p in err.absolute_path)
            logger.error("Schema validation error at %s: %s", path, err.message)
        raise RuntimeError(
            f"Schema validation failed with {len(errors)} error(s). "
            f"See log above for details."
        )

    logger.info("Schema validation passed")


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


def _build_review_notes(
    validation_report: Optional[dict[str, Any]] = None,
    name_validation_report: Optional[Any] = None,
    unknown_characters: Optional[dict[str, str]] = None,
) -> list[dict[str, Any]]:
    """Build review_notes list from validation and name-validation reports.

    Aggregates AI-flagged uncertainties into a unified, human-readable
    review checklist embedded directly in script.yaml.

    Args:
        validation_report: Validation report from Stage 5.
        name_validation_report: Name validation report from Stage 2.
        unknown_characters: Mapping of {original_name: assigned_minor_id}
            for characters not found in character_profiles.

    Returns:
        List of review note dicts.
    """
    notes: list[dict[str, Any]] = []

    # From Stage 5 validation report
    if validation_report:
        for issue in validation_report.get("issues", []):
            severity = issue.get("severity", "major")
            if severity == "critical":
                sev = "critical"
            elif severity == "major":
                sev = "major"
            else:
                sev = "minor"

            # Map issue_type to standardized category
            issue_type = issue.get("issue_type", issue.get("type", ""))
            if issue_type in ("unknown_character", "major_character_missing"):
                category = "character_uncertainty"
            elif issue_type in ("missing_source_reference", "empty_scene", "no_action_beats", "no_dialogue_beats"):
                category = "missing_info"
            else:
                category = issue.get("category", "ai_inference")

            notes.append({
                "severity": sev,
                "category": category,
                "description": issue.get("description", str(issue)),
                "suggestion": issue.get("suggestion", "请人工复核此处的角色或情节一致性。"),
                "location": issue.get("location"),
                "resolution": "pending",
            })

    # From Stage 2 name validation report
    if name_validation_report:
        if hasattr(name_validation_report, "issues"):
            nv_issues = name_validation_report.issues
        elif isinstance(name_validation_report, dict):
            nv_issues = name_validation_report.get("issues", [])
        else:
            nv_issues = []

        for issue in nv_issues:
            if hasattr(issue, "priority"):
                priority = issue.priority
            elif isinstance(issue, dict):
                priority = issue.get("priority", "medium")
            else:
                priority = "medium"

            sev = "major" if priority in ("high", "critical") else "minor"

            if hasattr(issue, "model_dump"):
                issue_dict = issue.model_dump()
            elif isinstance(issue, dict):
                issue_dict = issue
            else:
                issue_dict = {"description": str(issue)}

            notes.append({
                "severity": sev,
                "category": "character_uncertainty",
                "description": issue_dict.get("ai_judgment", issue_dict.get("description", "角色身份不确定")),
                "suggestion": issue_dict.get("suggested_action", "请确认角色名称和身份。"),
                "location": ", ".join(str(c) for c in issue_dict.get("chapters", []))
                             if issue_dict.get("chapters") else None,
                "resolution": "pending",
            })

    # From Stage 4 unknown characters
    if unknown_characters:
        for original_name, assigned_id in unknown_characters.items():
            notes.append({
                "severity": "major",
                "category": "character_uncertainty",
                "description": f"角色'{original_name}'无法匹配到已知角色档案（已分配临时ID: {assigned_id}）",
                "suggestion": f"请确认'{original_name}'的身份。若为主要角色，请在 character_profiles/ 中补充档案。",
                "location": f"character_id: {assigned_id}",
                "resolution": "pending",
            })

    if not notes:
        return notes

    # Strip None values from each note (schema doesn't allow nulls)
    notes = [{k: v for k, v in note.items() if v is not None} for note in notes]

    # Sort by severity
    severity_order = {"critical": 0, "major": 1, "minor": 2}
    notes.sort(key=lambda n: severity_order.get(n["severity"], 2))

    return notes


def _merge_existing_resolutions(
    existing_script_path: Path,
    new_notes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge resolution data from a prior review pass into newly built notes.

    Matches notes by description text. If a note was previously accepted,
    rejected, or skipped, that resolution is preserved even if the pipeline
    regenerates the note list.

    Args:
        existing_script_path: Path to an existing script.yaml.
        new_notes: Newly built review notes (all resolution="pending").

    Returns:
        Review notes list with existing resolutions merged in.
    """
    try:
        with open(existing_script_path, "r", encoding="utf-8") as f:
            existing_data = yaml.safe_load(f) or {}
    except Exception:
        return new_notes

    existing_notes = existing_data.get("review_notes", [])
    if not existing_notes:
        return new_notes

    # Build lookup: description -> existing resolution data
    existing_map: dict[str, dict[str, Any]] = {}
    for n in existing_notes:
        if isinstance(n, dict):
            desc = n.get("description", "")
            if desc and n.get("resolution", "pending") != "pending":
                existing_map[desc] = {
                    "resolution": n["resolution"],
                    "resolved_at": n.get("resolved_at"),
                }

    # Merge into new notes
    for note in new_notes:
        desc = note.get("description", "")
        if desc in existing_map:
            note["resolution"] = existing_map[desc]["resolution"]
            if existing_map[desc].get("resolved_at"):
                note["resolved_at"] = existing_map[desc]["resolved_at"]
            logger.debug("Merged existing resolution for note: %s", desc[:60])

    resolved_count = sum(
        1 for n in new_notes if n.get("resolution", "pending") != "pending"
    )
    if resolved_count:
        logger.info(
            "Preserved %d existing resolution(s) from previous review.", resolved_count
        )

    return new_notes


def serialize_script(
    metadata: dict[str, Any],
    character_roster: Any,
    settings: Any,
    episodes: list[Episode],
    output_dir: str,
    validation_report: Optional[dict[str, Any]] = None,
    typo_report: Optional[Any] = None,
    name_validation_report: Optional[Any] = None,
    unknown_characters: Optional[dict[str, str]] = None,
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
        name_validation_report: Optional name validation report.
        unknown_characters: Optional mapping of {name: minor_id} for
            characters not found in profiles.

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

        ep_data = {
            "episode_number": ep.episode_number if hasattr(ep, "episode_number") else ep.get("episode_number", 0),
            "title": ep.title if hasattr(ep, "title") else ep.get("title"),
            "logline": ep.logline if hasattr(ep, "logline") else ep.get("logline"),
            "scenes": scenes_data,
            "estimated_duration_sec": ep.estimated_duration_sec if hasattr(ep, "estimated_duration_sec") else ep.get("estimated_duration_sec", 0),
        }
        # Remove None values to avoid null in YAML output
        ep_data = {k: v for k, v in ep_data.items() if v is not None}
        episodes_data.append(ep_data)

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
        "actor_count": len(all_chars),
        "location_count": len(all_settings),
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
        raw = settings.model_dump(exclude_none=True)
        # Unwrap SettingLibrary's top-level "settings" key to avoid
        # double-nesting (settings.settings.xxx) in the output document.
        settings_data = raw.get("settings", raw)
    elif isinstance(settings, dict):
        # If dict already has a "settings" wrapper, unwrap it
        if "settings" in settings and isinstance(settings["settings"], dict):
            settings_data = settings["settings"]
        else:
            settings_data = settings

    # Build review notes from validation reports
    review_notes = _build_review_notes(
        validation_report=validation_report,
        name_validation_report=name_validation_report,
        unknown_characters=unknown_characters,
    )

    # Merge existing resolutions from a prior review pass (if any)
    if filepath.exists():
        review_notes = _merge_existing_resolutions(filepath, review_notes)

    document = {
        "metadata": metadata,
        "character_roster": roster_data,
        "settings": settings_data,
        "episodes": episodes_data,
        "review_notes": review_notes,
        "production_notes": production_notes,
    }

    if validation_report:
        document["validation_report"] = validation_report

    # Schema validation gate - fail before writing if output is invalid
    _validate_against_schema(document)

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
    unknown_characters: Optional[dict[str, str]] = None,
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
        unknown_characters: Optional mapping of {name: minor_id} for
            characters not found in profiles.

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
        name_validation_report=name_validation_report,
        unknown_characters=unknown_characters,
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
