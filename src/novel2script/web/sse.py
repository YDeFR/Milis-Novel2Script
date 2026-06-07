"""Server-Sent Events manager for real-time pipeline progress.

Thread-safe event queue per task. The pipeline thread publishes events
via call_soon_threadsafe; the SSE async endpoint subscribes and streams.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)


class EventManager:
    """Manages per-task SSE event queues for real-time progress updates."""

    def __init__(self) -> None:
        self._queues: dict[str, asyncio.Queue[dict[str, Any]]] = {}
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        """Set the asyncio event loop (called once on startup)."""
        self._loop = loop

    def create_queue(self, task_id: str) -> None:
        """Create an event queue for a task (idempotent)."""
        if task_id not in self._queues:
            self._queues[task_id] = asyncio.Queue()
            logger.debug("SSE queue created for task %s", task_id)

    def publish(self, task_id: str, event_type: str, data: dict[str, Any]) -> None:
        """Publish an event to a task's queue. Thread-safe.

        Args:
            task_id: Task identifier.
            event_type: Event type string (e.g. 'stage_started').
            data: Event payload dict.
        """
        if task_id not in self._queues:
            return
        if self._loop is None:
            return
        try:
            self._loop.call_soon_threadsafe(
                self._queues[task_id].put_nowait,
                {"event": event_type, "data": data},
            )
        except Exception:
            logger.warning(
                "Failed to publish SSE event for task %s", task_id, exc_info=True
            )

    def publish_close(self, task_id: str) -> None:
        """Send a sentinel to close the SSE stream."""
        if task_id not in self._queues:
            return
        if self._loop is None:
            return
        try:
            self._loop.call_soon_threadsafe(
                self._queues[task_id].put_nowait,
                None,  # sentinel
            )
        except Exception:
            pass

    async def subscribe(self, task_id: str):
        """Async generator yielding SSE-formatted strings.

        Yields ``None`` as sentinel when the stream is closed.
        """
        if task_id not in self._queues:
            self.create_queue(task_id)
        queue = self._queues[task_id]
        while True:
            event = await queue.get()
            if event is None:  # sentinel
                break
            yield f"event: {event['event']}\ndata: {json.dumps(event['data'], ensure_ascii=False)}\n\n"

    def remove_queue(self, task_id: str) -> None:
        """Remove a task's event queue."""
        self._queues.pop(task_id, None)
        logger.debug("SSE queue removed for task %s", task_id)
