"""HTML page routes rendered with Jinja2."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse
from jinja2 import Environment, FileSystemLoader

router = APIRouter(tags=["pages"])


def _get_env(request: Request) -> Environment:
    templates_dir = request.app.state.templates_dir
    return Environment(
        loader=FileSystemLoader(str(templates_dir)),
        autoescape=True,
    )


def _render(request: Request, template: str, **kwargs: Any) -> HTMLResponse:
    env = _get_env(request)
    tpl = env.get_template(template)
    return HTMLResponse(tpl.render(**kwargs))


def _task_context(request: Request, task_id: str | None = None) -> dict[str, Any]:
    """Build common template context including task list for nav."""
    task_manager = request.app.state.task_manager
    tasks = task_manager.list_tasks()
    ctx: dict[str, Any] = {"tasks": tasks, "task_id": task_id}
    if task_id:
        task = task_manager.get_task(task_id)
        ctx["task"] = task
    return ctx


# ------------------------------------------------------------------
# Page routes
# ------------------------------------------------------------------


@router.get("/", response_class=HTMLResponse)
async def index(request: Request) -> HTMLResponse:
    """Dashboard: upload form + task list."""
    ctx = _task_context(request)
    return _render(request, "index.html", **ctx)


@router.get("/tasks/{task_id}", response_class=HTMLResponse)
async def task_detail(request: Request, task_id: str) -> HTMLResponse:
    """Pipeline progress viewer with 8-stage stepper."""
    ctx = _task_context(request, task_id)
    if not ctx.get("task"):
        raise HTTPException(status_code=404, detail="Task not found")
    return _render(request, "task_detail.html", **ctx)


@router.get("/tasks/{task_id}/script", response_class=HTMLResponse)
async def script_viewer(request: Request, task_id: str) -> HTMLResponse:
    """Script viewer with episode sidebar, scene cards, and beat rendering."""
    ctx = _task_context(request, task_id)
    if not ctx.get("task"):
        raise HTTPException(status_code=404, detail="Task not found")
    # Load episodes for initial render
    task_dir = _get_task_dir(request, task_id)
    try:
        script_path = Path(task_dir) / "output" / "script.yaml"
        if script_path.exists():
            with open(script_path, "r", encoding="utf-8") as f:
                script_data = yaml.safe_load(f) or {}
            ctx["script"] = {
                "metadata": script_data.get("metadata", {}),
                "episodes": script_data.get("episodes", []),
            }
    except Exception:
        ctx["script"] = {"metadata": {}, "episodes": []}
    return _render(request, "script_viewer.html", **ctx)


@router.get("/tasks/{task_id}/characters", response_class=HTMLResponse)
async def character_list(request: Request, task_id: str) -> HTMLResponse:
    """Character roster page."""
    ctx = _task_context(request, task_id)
    if not ctx.get("task"):
        raise HTTPException(status_code=404, detail="Task not found")
    task_dir = _get_task_dir(request, task_id)
    try:
        roster_path = Path(task_dir) / "output" / "character_roster.yaml"
        if roster_path.exists():
            with open(roster_path, "r", encoding="utf-8") as f:
                ctx["roster"] = yaml.safe_load(f) or {}
        profiles_dir = Path(task_dir) / "output" / "character_profiles"
        profiles = []
        if profiles_dir.is_dir():
            for pf in sorted(profiles_dir.glob("*.yaml")):
                with open(pf, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
                profiles.append(data)
        ctx["profiles"] = profiles
    except Exception:
        ctx["roster"] = {}
        ctx["profiles"] = []
    return _render(request, "character_list.html", **ctx)


@router.get("/tasks/{task_id}/characters/{character_id}", response_class=HTMLResponse)
async def character_detail(
    request: Request, task_id: str, character_id: str
) -> HTMLResponse:
    """Single character detail page."""
    ctx = _task_context(request, task_id)
    if not ctx.get("task"):
        raise HTTPException(status_code=404, detail="Task not found")
    task_dir = _get_task_dir(request, task_id)
    profile_path = (
        Path(task_dir) / "output" / "character_profiles" / f"{character_id}.yaml"
    )
    if not profile_path.exists():
        raise HTTPException(status_code=404, detail="Character not found")
    with open(profile_path, "r", encoding="utf-8") as f:
        ctx["profile"] = yaml.safe_load(f) or {}
    return _render(request, "character_detail.html", **ctx)


@router.get("/tasks/{task_id}/review", response_class=HTMLResponse)
async def review_page(request: Request, task_id: str) -> HTMLResponse:
    """Interactive review page."""
    ctx = _task_context(request, task_id)
    if not ctx.get("task"):
        raise HTTPException(status_code=404, detail="Task not found")
    return _render(request, "review.html", **ctx)


def _get_task_dir(request: Request, task_id: str) -> str:
    task_manager = request.app.state.task_manager
    return str(task_manager.tasks_dir / task_id)
