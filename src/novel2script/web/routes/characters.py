"""Character viewer API: roster and profile data."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix="/tasks", tags=["characters"])


def _get_task_dir(request: Request, task_id: str) -> str:
    task_manager = request.app.state.task_manager
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return str(task_manager.tasks_dir / task_id)


@router.get("/{task_id}/characters")
async def get_characters(request: Request, task_id: str) -> dict[str, Any]:
    """Get the character roster and all profiles."""
    task_dir = _get_task_dir(request, task_id)
    output_dir = Path(task_dir) / "output"

    roster_path = output_dir / "character_roster.yaml"
    roster = {}
    if roster_path.exists():
        with open(roster_path, "r", encoding="utf-8") as f:
            roster = yaml.safe_load(f) or {}

    # Load individual profiles
    profiles_dir = output_dir / "character_profiles"
    profiles = []
    if profiles_dir.is_dir():
        for pf in sorted(profiles_dir.glob("*.yaml")):
            with open(pf, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            profiles.append({
                "character_id": data.get("character_id", pf.stem),
                "name": data.get("name", pf.stem),
                "role": data.get("role", ""),
                "importance": data.get("importance", 1),
                "first_appearance_chapter": data.get("first_appearance_chapter"),
                "file": pf.name,
            })

    return {
        "roster": roster,
        "profiles": profiles,
    }


@router.get("/{task_id}/characters/{character_id}")
async def get_character_profile(
    request: Request, task_id: str, character_id: str
) -> dict[str, Any]:
    """Get a single character's full profile."""
    task_dir = _get_task_dir(request, task_id)
    profile_path = Path(task_dir) / "output" / "character_profiles" / f"{character_id}.yaml"

    if not profile_path.exists():
        raise HTTPException(status_code=404, detail="Character profile not found")

    with open(profile_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}
