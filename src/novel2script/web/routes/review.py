"""Review API: load notes, resolve with auto-fixes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter(prefix="/tasks", tags=["review"])


class ResolveRequest(BaseModel):
    action: str  # "accept", "reject", "skip"


def _get_task_dir(request: Request, task_id: str) -> str:
    task_manager = request.app.state.task_manager
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return str(task_manager.tasks_dir / task_id)


def _load_script_data(task_dir: str) -> tuple[dict[str, Any], str]:
    """Load script.yaml, return (data, path)."""
    script_path = Path(task_dir) / "output" / "script.yaml"
    if not script_path.exists():
        raise HTTPException(status_code=404, detail="Script not found. Pipeline may not be complete.")
    with open(script_path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    return data, str(script_path)


def _save_script_data(script_data: dict[str, Any], task_dir: str) -> None:
    """Save script data back to script.yaml."""
    script_path = Path(task_dir) / "output" / "script.yaml"
    from novel2script.utils.io import write_yaml
    write_yaml(str(script_path), script_data)


@router.get("/{task_id}/review/notes")
async def get_review_notes(request: Request, task_id: str) -> dict[str, Any]:
    """Get review notes with summary counts."""
    from novel2script.review import load_review_notes

    task_dir = _get_task_dir(request, task_id)
    script_path = str(Path(task_dir) / "output" / "script.yaml")
    if not Path(script_path).exists():
        raise HTTPException(status_code=404, detail="Script not found.")

    notes = load_review_notes(script_path)

    # Count by status and severity
    counts = {"total": len(notes), "pending": 0, "accepted": 0, "rejected": 0}
    by_severity = {"critical": 0, "major": 0, "minor": 0}
    by_category: dict[str, int] = {}

    for note in notes:
        res = note.get("resolution", "pending")
        counts[res] = counts.get(res, 0) + 1
        sev = note.get("severity", "major")
        by_severity[sev] = by_severity.get(sev, 0) + 1
        cat = note.get("category", "unknown")
        by_category[cat] = by_category.get(cat, 0) + 1

    return {
        "notes": notes,
        "counts": counts,
        "by_severity": by_severity,
        "by_category": by_category,
    }


@router.post("/{task_id}/review/{note_index}")
async def resolve_review_note(
    request: Request,
    task_id: str,
    note_index: int,
    body: ResolveRequest,
) -> dict[str, Any]:
    """Resolve a single review note.

    Accept triggers category-specific auto-fixes (e.g. adding unknown
    characters to the roster, merging duplicate characters).
    """
    if body.action not in ("accept", "reject", "skip"):
        raise HTTPException(status_code=400, detail="Action must be accept, reject, or skip")

    from novel2script.review import resolve_note

    task_dir = _get_task_dir(request, task_id)
    script_data, _ = _load_script_data(task_dir)
    output_dir = str(Path(task_dir) / "output")

    notes = script_data.get("review_notes", [])
    if note_index < 0 or note_index >= len(notes):
        raise HTTPException(status_code=404, detail="Note index out of range")

    note = notes[note_index]
    if not isinstance(note, dict):
        raise HTTPException(status_code=400, detail="Invalid note format")

    note.setdefault("resolution", "pending")

    try:
        script_data = resolve_note(note, script_data, output_dir, body.action)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to resolve note: {e}")

    # Save updated script
    _save_script_data(script_data, task_dir)

    # Return updated counts
    counts = {"total": len(notes), "pending": 0, "accepted": 0, "rejected": 0}
    for n in notes:
        if isinstance(n, dict):
            res = n.get("resolution", "pending")
            counts[res] = counts.get(res, 0) + 1

    return {"ok": True, "note_index": note_index, "action": body.action, "counts": counts}
