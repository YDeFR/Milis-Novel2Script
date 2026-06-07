"""Script viewer API: episodes and scene data."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException, Request

router = APIRouter(prefix="/tasks", tags=["scripts"])


def _load_script(task_dir: str) -> dict[str, Any]:
    """Load script.yaml from a task directory."""
    path = Path(task_dir) / "output" / "script.yaml"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Script not found. Pipeline may not be complete.")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _get_task_dir(request: Request, task_id: str) -> str:
    task_manager = request.app.state.task_manager
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return str(task_manager.tasks_dir / task_id)


@router.get("/{task_id}/episodes")
async def get_episodes(request: Request, task_id: str) -> list[dict[str, Any]]:
    """Get all episodes for a task."""
    task_dir = _get_task_dir(request, task_id)
    script = _load_script(task_dir)
    episodes = script.get("episodes", [])
    # Remove heavy beat data for listing, keep summary info
    summary = []
    for ep in episodes:
        scenes_summary = []
        for sc in ep.get("scenes", []):
            scenes_summary.append({
                "scene_id": sc.get("scene_id", ""),
                "scene_number": sc.get("scene_number", 0),
                "setting_name": sc.get("setting_name", ""),
                "heading": sc.get("heading", ""),
                "type": sc.get("type", ""),
                "characters_present": sc.get("characters_present", []),
                "estimated_duration_sec": sc.get("estimated_duration_sec", 0),
                "beat_count": len(sc.get("beats", [])),
            })
        summary.append({
            "episode_number": ep.get("episode_number", 0),
            "title": ep.get("title", ""),
            "logline": ep.get("logline", ""),
            "estimated_duration_sec": ep.get("estimated_duration_sec", 0),
            "scenes": scenes_summary,
        })
    return summary


@router.get("/{task_id}/scenes/{scene_id}")
async def get_scene(request: Request, task_id: str, scene_id: str) -> dict[str, Any]:
    """Get a single scene with full beat data."""
    task_dir = _get_task_dir(request, task_id)
    script = _load_script(task_dir)
    for ep in script.get("episodes", []):
        for sc in ep.get("scenes", []):
            if sc.get("scene_id") == scene_id:
                return sc
    raise HTTPException(status_code=404, detail="Scene not found")
