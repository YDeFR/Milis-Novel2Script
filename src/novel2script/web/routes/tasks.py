"""Task API routes: upload, list, get, start, SSE stream."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.responses import StreamingResponse

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("/upload")
async def upload(request: Request, file: UploadFile) -> dict[str, Any]:
    """Upload a novel file and create a new conversion task."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")
    task_manager = request.app.state.task_manager
    task = task_manager.create_task(file.filename, content)
    return {"ok": True, "task": task}


@router.get("")
async def list_tasks(request: Request) -> list[dict[str, Any]]:
    """List all tasks, newest first."""
    task_manager = request.app.state.task_manager
    return task_manager.list_tasks()


@router.get("/{task_id}")
async def get_task(request: Request, task_id: str) -> dict[str, Any]:
    """Get a single task's status."""
    task_manager = request.app.state.task_manager
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post("/{task_id}/start")
async def start_task(request: Request, task_id: str) -> dict[str, Any]:
    """Start the pipeline for a queued task."""
    task_manager = request.app.state.task_manager
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    try:
        task_manager.start_pipeline(task_id)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"ok": True, "task_id": task_id, "status": "running"}


@router.get("/{task_id}/stream")
async def stream_events(request: Request, task_id: str):
    """SSE endpoint for real-time pipeline progress."""
    task_manager = request.app.state.task_manager
    event_manager = request.app.state.event_manager

    # Verify task exists
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    async def _generate():
        async for sse_msg in event_manager.subscribe(task_id):
            yield sse_msg

    return StreamingResponse(
        _generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
