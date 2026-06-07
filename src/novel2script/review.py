"""Interactive human review workflow for AI-generated script notes.

Provides a CLI-driven review interface that lets the author step through
each review note (loaded from script.yaml) and choose to accept, reject,
or skip it. Accepted notes trigger category-specific auto-fixes.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import yaml
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from novel2script.utils.io import ensure_dir, write_yaml

logger = logging.getLogger(__name__)

console = Console()

# Severity display mapping
_SEVERITY_STYLE = {
    "critical": "bold red",
    "major": "yellow",
    "minor": "dim white",
}
_SEVERITY_LABEL = {
    "critical": "CRITICAL",
    "major": "MAJOR",
    "minor": "MINOR",
}

# Characters whose profile should NOT be created (generic/collective nouns)
_GENERIC_CHAR_PATTERNS = [
    re.compile(r"众", re.IGNORECASE),
    re.compile(r"群", re.IGNORECASE),
    re.compile(r"们", re.IGNORECASE),
]


def load_review_notes(script_path: str) -> list[dict[str, Any]]:
    """Load review_notes from a script YAML file.

    Args:
        script_path: Path to script.yaml.

    Returns:
        List of review note dicts, or empty list if none found.
    """
    path = Path(script_path)
    if not path.exists():
        logger.warning("Script file not found: %s", path)
        return []

    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}

    notes = data.get("review_notes", [])
    if not notes:
        return []

    # Normalize: ensure resolution field exists
    for note in notes:
        if not isinstance(note, dict):
            continue
        note.setdefault("resolution", "pending")

    return notes


def display_note(note: dict[str, Any], index: int, total: int) -> None:
    """Display a single review note using a rich Panel.

    Args:
        note: The review note dict.
        index: 1-based index of this note.
        total: Total number of notes.
    """
    severity = note.get("severity", "major")
    style = _SEVERITY_STYLE.get(severity, "white")
    sev_label = _SEVERITY_LABEL.get(severity, severity.upper())

    # Build panel content
    content_lines = [
        f"Severity:   [{style}]{sev_label}[/{style}]",
        f"Category:   {note.get('category', 'unknown')}",
    ]
    if note.get("location"):
        content_lines.append(f"Location:   {note.get('location')}")
    content_lines.append("")
    content_lines.append(f"Description:")
    content_lines.append(f"  {note.get('description', 'No description')}")
    content_lines.append("")
    content_lines.append(f"Suggestion:")
    content_lines.append(f"  {note.get('suggestion', 'No suggestion')}")

    resolution = note.get("resolution", "pending")
    if resolution != "pending":
        content_lines.append("")
        content_lines.append(f"[dim]Status: {resolution}[/dim]")

    panel = Panel(
        "\n".join(content_lines),
        title=f"Review Note {index}/{total}",
        border_style=style,
    )
    console.print(panel)


def _parse_unknown_character_note(note: dict[str, Any]) -> tuple[Optional[str], Optional[str]]:
    """Extract original name and assigned ID from an unknown-character note.

    Looks for patterns like:
      - "角色'守城卫兵'无法匹配到已知角色档案（已分配临时ID: minor_char_1）"
      - "场景 ch2_sc1 中的'守城卫兵'未在角色档案中定义"
      - "character_id: minor_char_1" in location

    Returns:
        (original_name, assigned_minor_id) or (None, None) if parsing fails.
    """
    desc = note.get("description", "")
    location = note.get("location", "")

    # Try multiple patterns to extract original name from description
    original_name = None
    for pattern in [
        r"角色[「''](.+?)[」'']",   # 角色'name'
        r"中的[「''](.+?)[」'']",    # ...中的'name'
        r"[「'']([^」'']{1,10})[」'']",  # any short quoted string
    ]:
        name_match = re.search(pattern, desc)
        if name_match:
            original_name = name_match.group(1)
            break

    # Try to extract assigned ID from description: 临时ID: XXX)
    id_match = re.search(r"临时ID[：:]\s*(\S+)\)", desc)
    assigned_id = id_match.group(1) if id_match else None

    # Try location field: character_id: XXX
    if not assigned_id:
        loc_match = re.search(r"character_id[：:]\s*(\S+)", location)
        assigned_id = loc_match.group(1) if loc_match else None

    return original_name, assigned_id


def _parse_merge_note(note: dict[str, Any]) -> list[str]:
    """Extract character names involved in a merge suggestion.

    Returns:
        List of character names to merge.
    """
    suggestion = note.get("suggestion", "")
    description = note.get("description", "")
    combined = f"{description} {suggestion}"

    names: list[str] = []
    # Look for quoted names (Chinese or Latin quotes)
    name_matches = re.findall(r"[「'\"](.+?)[」'\"]", combined)
    names.extend(name_matches)

    return list(dict.fromkeys(names))  # deduplicate preserving order


def _is_merge_note(note: dict[str, Any]) -> bool:
    """Check if a note is a character merge suggestion."""
    suggestion = note.get("suggestion", "")
    description = note.get("description", "")
    combined = f"{description} {suggestion}".lower()
    return any(kw in combined for kw in ("merge", "合并", "同一人", "same person", "别名", "alias"))


def _is_unknown_character_note(note: dict[str, Any]) -> bool:
    """Check if a note is about an unknown/minor character."""
    desc = note.get("description", "")
    location = note.get("location", "")
    combined = f"{desc} {location}"
    return bool(
        re.search(r"minor_char_\d+", combined)
        or re.search(r"未在角色档案中定义", desc)
        or re.search(r"无法匹配到已知角色", desc)
    )


def _name_to_id(name: str) -> str:
    """Convert a character name to its ID form (same logic as stage2)."""
    safe = re.sub(r"[^\w\u4e00-\u9fff]", "_", name.lower().strip())
    return safe or f"char_{hash(name) % 10000}"


def resolve_note(
    note: dict[str, Any],
    script_data: dict[str, Any],
    output_dir: str,
    action: str,
) -> dict[str, Any]:
    """Apply the chosen action to a review note.

    Accept triggers category-specific auto-fixes:
    - character_uncertainty (unknown_char): adds minor character entry
    - character_uncertainty (merge): performs character merge
    - ai_inference, missing_info, setting_uncertainty: mark accepted only

    Reject marks the note as rejected without data changes.
    Skip leaves the note as pending.

    Args:
        note: The review note dict (mutated in place).
        script_data: The full script YAML data dict (mutated in place).
        output_dir: Output directory for profile files.
        action: One of "accept", "reject", "skip".

    Returns:
        Updated script_data dict.
    """
    now = datetime.now(timezone.utc).isoformat()

    if action == "accept":
        note["resolution"] = "accepted"
        note["resolved_at"] = now
        category = note.get("category", "")

        if category == "character_uncertainty":
            if _is_unknown_character_note(note):
                _accept_unknown_character(note, script_data, output_dir)
            elif _is_merge_note(note):
                _accept_character_merge(note, script_data, output_dir)
            else:
                logger.info("Character uncertainty note (generic): no auto-fix applied.")

        elif category in ("ai_inference", "missing_info", "setting_uncertainty"):
            logger.info(
                "Accepted note (category=%s): no auto-fix available, AI version kept.",
                category,
            )
        else:
            logger.info("Accepted note: no auto-fix for category '%s'.", category)

    elif action == "reject":
        note["resolution"] = "rejected"
        note["resolved_at"] = now
        logger.info("Note rejected.")

    elif action == "skip":
        # Leave as pending for next review session
        logger.info("Note skipped (remains pending).")

    return script_data


def _accept_unknown_character(
    note: dict[str, Any],
    script_data: dict[str, Any],
    output_dir: str,
) -> None:
    """Auto-fix: add an unknown character to the minor_characters roster.

    Creates a minimal character profile file and adds an entry to
    character_roster.minor_characters.
    """
    original_name, assigned_id = _parse_unknown_character_note(note)

    if not original_name:
        logger.info("Could not parse original character name from note; skipping auto-fix.")
        return

    # Skip generic/collective nouns (e.g. "众人")
    for pattern in _GENERIC_CHAR_PATTERNS:
        if pattern.search(original_name):
            logger.info(
                "Skipping generic character '%s' (matches collective noun pattern).",
                original_name,
            )
            return

    char_id = assigned_id or _name_to_id(original_name)

    # Parse source chapter from location
    source_chapter = None
    location = note.get("location", "")
    ch_match = re.search(r"ch(\d+)", location)
    if ch_match:
        source_chapter = int(ch_match.group(1))

    # Add to minor_characters in roster
    roster = script_data.get("character_roster") or {}
    if not isinstance(roster, dict):
        roster = {}
        script_data["character_roster"] = roster

    minor_chars: list[dict] = roster.setdefault("minor_characters", [])
    existing = next((m for m in minor_chars if m.get("name") == original_name), None)
    if existing:
        chapters = existing.setdefault("appears_in", [])
        if source_chapter is not None and source_chapter not in chapters:
            chapters.append(source_chapter)
        logger.info("Character '%s' already in minor_characters; updated appears_in.", original_name)
    else:
        entry: dict[str, Any] = {
            "name": original_name,
            "appears_in": [source_chapter] if source_chapter is not None else [],
            "notes": f"Auto-created from review note (ID: {char_id})",
        }
        minor_chars.append(entry)
        logger.info("Added '%s' to minor_characters.", original_name)

    # Create minimal character profile for traceability
    profiles_dir = ensure_dir(Path(output_dir) / "character_profiles")
    profile_path = profiles_dir / f"{char_id}.yaml"

    if not profile_path.exists():
        profile = {
            "character_id": char_id,
            "name": original_name,
            "aliases": [],
            "role": "MINOR",
            "archetype": None,
            "importance": 1,
            "physical": {
                "age_estimate": None,
                "gender": None,
                "height": None,
                "appearance": None,
                "distinguishing_features": [],
            },
            "personality": {
                "traits": [],
                "mbti_guess": None,
                "inner_conflict": None,
            },
            "speech": {
                "pattern": None,
                "catchphrases": [],
                "vocabulary_level": None,
                "accent_dialect": None,
            },
            "relationships": [],
            "arc": {
                "start_state": None,
                "midpoint": None,
                "end_state": None,
                "key_scenes": [],
            },
            "casting_notes": None,
            "first_appearance_chapter": source_chapter,
            "chapters_appeared": [source_chapter] if source_chapter is not None else [],
            "source_evidence": [f"Flagged by review note: {note.get('description', '')}"],
        }
        write_yaml(str(profile_path), profile)
        logger.info("Created placeholder profile: %s", profile_path)


def _accept_character_merge(
    note: dict[str, Any],
    script_data: dict[str, Any],
    output_dir: str,
) -> None:
    """Auto-fix: merge two characters identified as the same person.

    Updates character_profiles/{id}.yaml files and character_roster.
    The longer name is kept as primary; the other becomes an alias.
    """
    names = _parse_merge_note(note)
    if len(names) < 2:
        logger.info("Could not parse two character names from merge note; skipping auto-fix.")
        return

    # Determine which name to keep (longer = primary)
    names.sort(key=len, reverse=True)
    primary_name = names[0]
    secondary_name = names[1]

    primary_id = _name_to_id(primary_name)
    secondary_id = _name_to_id(secondary_name)

    profiles_dir = Path(output_dir) / "character_profiles"
    primary_profile_path = profiles_dir / f"{primary_id}.yaml"
    secondary_profile_path = profiles_dir / f"{secondary_id}.yaml"

    primary_profile: dict[str, Any] = {}
    secondary_profile: dict[str, Any] = {}

    if primary_profile_path.exists():
        with open(primary_profile_path, "r", encoding="utf-8") as f:
            primary_profile = yaml.safe_load(f) or {}

    if secondary_profile_path.exists():
        with open(secondary_profile_path, "r", encoding="utf-8") as f:
            secondary_profile = yaml.safe_load(f) or {}

    # --- Merge aliases ---
    existing_aliases: list[str] = primary_profile.get("aliases", [])
    if secondary_name not in existing_aliases:
        existing_aliases.append(secondary_name)
    for alias in secondary_profile.get("aliases", []):
        if alias not in existing_aliases:
            existing_aliases.append(alias)
    primary_profile["aliases"] = existing_aliases

    # --- Merge chapters_appeared ---
    primary_chapters: list[int] = primary_profile.get("chapters_appeared", [])
    for ch in secondary_profile.get("chapters_appeared", []):
        if ch not in primary_chapters:
            primary_chapters.append(ch)
    primary_profile["chapters_appeared"] = sorted(primary_chapters)

    # --- Update first_appearance_chapter to the minimum ---
    all_chapters = primary_chapters + secondary_profile.get("chapters_appeared", [])
    if all_chapters:
        primary_profile["first_appearance_chapter"] = min(all_chapters)
    elif primary_profile.get("first_appearance_chapter") is None:
        primary_profile["first_appearance_chapter"] = secondary_profile.get(
            "first_appearance_chapter"
        )

    # --- Merge source_evidence ---
    existing_evidence: list[str] = primary_profile.get("source_evidence", [])
    for ev in secondary_profile.get("source_evidence", []):
        if ev not in existing_evidence:
            existing_evidence.append(ev)
    primary_profile["source_evidence"] = existing_evidence

    # --- Write back primary ---
    write_yaml(str(primary_profile_path), primary_profile)
    logger.info("Updated primary profile: %s", primary_profile_path)

    # --- Remove secondary profile ---
    if secondary_profile_path.exists():
        secondary_profile_path.unlink()
        logger.info("Removed merged-away profile: %s", secondary_profile_path)

    # --- Update character_roster ---
    roster = script_data.get("character_roster") or {}
    if isinstance(roster, dict):
        characters = roster.get("characters") or {}
        if secondary_id in characters:
            del characters[secondary_id]
            logger.info("Removed '%s' from character roster.", secondary_id)

    logger.info("Merge complete: '%s' merged into '%s'.", secondary_name, primary_name)


def run_review(output_dir: str, auto_mode: bool = False) -> dict[str, Any]:
    """Run the interactive review workflow.

    1. Load script.yaml from output_dir.
    2. Filter pending review notes.
    3. Display each note interactively and collect author decisions.
    4. Apply category-specific auto-fixes for accepted notes.
    5. Write back updated script.yaml.
    6. Re-run Stage 7 serialization.

    Args:
        output_dir: Directory containing script.yaml and character_profiles/.
        auto_mode: If True, auto-accept all high-confidence notes without prompting.
                   Currently reserved for future use; implements same interactive flow.

    Returns:
        Summary dict with counts of accepted/rejected/skipped.
    """
    output_path = Path(output_dir)
    script_path = output_path / "script.yaml"

    if not script_path.exists():
        console.print(f"[red]Error:[/red] script.yaml not found in {output_dir}")
        return {"accepted": 0, "rejected": 0, "skipped": 0, "total": 0}

    # Load script data
    with open(script_path, "r", encoding="utf-8") as f:
        script_data = yaml.safe_load(f) or {}

    notes = script_data.get("review_notes", [])
    if not notes:
        console.print("[green]No review notes found. Script is clean![/green]")
        return {"accepted": 0, "rejected": 0, "skipped": 0, "total": 0}

    # Filter for pending notes
    pending = [
        (i, n) for i, n in enumerate(notes)
        if isinstance(n, dict) and n.get("resolution", "pending") == "pending"
    ]

    if not pending:
        console.print("[green]All review notes have been resolved![/green]")
        already = {"accepted": 0, "rejected": 0, "skipped": 0}
        for n in notes:
            if isinstance(n, dict):
                res = n.get("resolution", "pending")
                if res in already:
                    already[res] += 1
        already["total"] = len(notes)
        console.print(
            f"  Accepted: {already['accepted']}, "
            f"Rejected: {already['rejected']}, "
            f"Skipped: {already['skipped']}"
        )
        return already

    total_pending = len(pending)
    console.print(f"\n[bold]Review Notes: {total_pending} pending[/bold]\n")

    counts = {"accepted": 0, "rejected": 0, "skipped": 0}

    for idx, (orig_idx, note) in enumerate(pending):
        display_note(note, idx + 1, total_pending)

        if auto_mode:
            # Auto mode: accept if severity is minor, else prompt
            if note.get("severity") == "minor":
                action = "accept"
                console.print("[dim]Auto-accepting minor note...[/dim]")
            else:
                action = "skip"
                console.print("[dim]Auto-skipping non-minor note...[/dim]")
        else:
            action = _prompt_action()

        if action == "quit":
            console.print("[yellow]Saving progress and exiting...[/yellow]")
            break

        counts[action] = counts.get(action, 0) + 1
        resolve_note(note, script_data, str(output_path), action)
        console.print()

    # Write back updated script data
    with open(script_path, "r", encoding="utf-8") as f:
        original_raw = f.read()
    # Only write if we actually changed something
    script_data["review_notes"] = notes

    # Re-serialize through Stage 7 functions
    _reserialize(script_data, str(output_path))

    # Summary
    console.print("\n[bold green]Review complete.[/bold green]")
    console.print(
        f"  Accepted: {counts.get('accepted', 0)}  "
        f"Rejected: {counts.get('rejected', 0)}  "
        f"Skipped: {counts.get('skipped', 0)}"
    )
    console.print(f"\nUpdated script written to: [cyan]{script_path}[/cyan]")

    counts["total"] = total_pending
    return counts


def _prompt_action() -> str:
    """Prompt the user for an action.

    Returns:
        One of: accept, reject, skip, quit
    """
    while True:
        choice = console.input(
            "\\[[bold green]A[/bold green]]ccept  "
            "\\[[bold red]R[/bold red]]eject  "
            "\\[[dim]S[/dim]]kip  "
            "\\[[dim]Q[/dim]]uit → "
        ).strip().lower()

        if choice in ("a", "accept"):
            return "accept"
        elif choice in ("r", "reject"):
            return "reject"
        elif choice in ("s", "skip"):
            return "skip"
        elif choice in ("q", "quit"):
            return "quit"
        else:
            console.print("[yellow]Invalid choice. Please enter A, R, S, or Q.[/yellow]")


def _reserialize(script_data: dict[str, Any], output_dir: str) -> None:
    """Re-serialize script data through Stage 7 functions.

    Writes back script.yaml with updated review_notes and any changes
    to character_roster that were applied during review.

    Args:
        script_data: The updated script data dict.
        output_dir: Output directory path.
    """
    # Directly write the updated script data back
    script_path = Path(output_dir) / "script.yaml"
    write_yaml(str(script_path), script_data)
    logger.info("Re-serialized script to %s", script_path)
