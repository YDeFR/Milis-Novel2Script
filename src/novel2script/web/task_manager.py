"""Task manager for the web interface.

Handles task lifecycle: creation, background pipeline execution,
status tracking via SQLite, and SSE progress notifications.
"""

from __future__ import annotations

import logging
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

logger = logging.getLogger(__name__)

# Stage definition for progress tracking
STAGES = [
    ("stage0", "Text Preprocessing"),
    ("stage1", "Chapter Segmentation"),
    ("stage2", "Character System"),
    ("stage3", "Setting & Plot Analysis"),
    ("stage4", "Scene Conversion"),
    ("stage5", "Cross-Validation"),
    ("stage6", "Episode Assembly"),
    ("stage7", "YAML Serialization"),
]

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    title TEXT,
    status TEXT NOT NULL DEFAULT 'queued',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    stage TEXT,
    stage_message TEXT,
    error TEXT
);
"""


class TaskManager:
    """Manages conversion tasks with SQLite persistence and background execution."""

    def __init__(
        self,
        tasks_dir: str,
        event_manager: Any,  # EventManager (lazy import to avoid circular)
    ) -> None:
        self.tasks_dir = Path(tasks_dir)
        self.tasks_dir.mkdir(parents=True, exist_ok=True)
        self.event_manager = event_manager
        self.db_path = self.tasks_dir / "tasks.db"
        self._lock = threading.Lock()

        self._init_db()

    def _init_db(self) -> None:
        with sqlite3.connect(str(self.db_path)) as conn:
            conn.execute(SCHEMA_SQL)
            conn.commit()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def create_task(self, filename: str, content: bytes) -> dict[str, Any]:
        """Create a new task from uploaded file content.

        Args:
            filename: Original upload filename.
            content: Raw file bytes.

        Returns:
            Task dict.
        """
        task_id = uuid.uuid4().hex[:12]
        task_dir = self.tasks_dir / task_id
        task_dir.mkdir(parents=True, exist_ok=True)

        # Save input file
        input_path = task_dir / "input.txt"
        input_path.write_bytes(content)

        # Decode to get title (best effort)
        title = filename
        try:
            text = content.decode("utf-8", errors="replace")
            # Try to extract first meaningful line as title
            for line in text.splitlines():
                line = line.strip()
                if line and len(line) > 2 and not line.startswith("#"):
                    title = line[:80]
                    break
        except Exception:
            pass

        now = datetime.now(timezone.utc).isoformat()

        with self._get_conn() as conn:
            conn.execute(
                """INSERT INTO tasks (id, title, status, created_at, updated_at)
                   VALUES (?, ?, 'queued', ?, ?)""",
                (task_id, title, now, now),
            )
            conn.commit()

        # Create SSE queue
        self.event_manager.create_queue(task_id)

        logger.info("Created task %s: %s", task_id, title)
        return self.get_task(task_id)

    def get_task(self, task_id: str) -> dict[str, Any]:
        """Get a single task by ID."""
        with self._get_conn() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if row is None:
                return {}
            return dict(row)

    def list_tasks(self) -> list[dict[str, Any]]:
        """List all tasks, newest first."""
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM tasks ORDER BY created_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def _update_task(
        self,
        task_id: str,
        **kwargs: Any,
    ) -> None:
        """Update task fields."""
        kwargs["updated_at"] = datetime.now(timezone.utc).isoformat()
        set_clause = ", ".join(f"{k} = ?" for k in kwargs)
        values = list(kwargs.values()) + [task_id]
        with self._get_conn() as conn:
            conn.execute(
                f"UPDATE tasks SET {set_clause} WHERE id = ?",
                values,
            )
            conn.commit()

    # ------------------------------------------------------------------
    # Pipeline execution
    # ------------------------------------------------------------------

    def start_pipeline(
        self,
        task_id: str,
        config: Optional[dict[str, Any]] = None,
    ) -> None:
        """Start the pipeline in a background thread.

        Args:
            task_id: Task to run.
            config: Optional config dict (otherwise uses defaults).
        """
        task = self.get_task(task_id)
        if not task:
            raise ValueError(f"Task not found: {task_id}")

        if task["status"] == "running":
            raise ValueError(f"Task {task_id} is already running")

        # Update status
        self._update_task(task_id, status="running", error=None)
        self.event_manager.publish(
            task_id, "pipeline_started", {"task_id": task_id}
        )

        # Get input file path
        input_path = str(self.tasks_dir / task_id / "input.txt")
        output_dir = str(self.tasks_dir / task_id / "output")

        # Load config
        if config is None:
            from novel2script.utils.config import load_config
            config = load_config(None)

        # Build LLM provider
        llm_config = config.get("llm", {})
        api_key = (
            llm_config.get("api_key")
            or os.environ.get("OPENAI_API_KEY")
            or os.environ.get("DEEPSEEK_API_KEY")
        )

        if not api_key:
            self._update_task(
                task_id,
                status="failed",
                error="No API key configured",
            )
            self.event_manager.publish(
                task_id,
                "pipeline_failed",
                {"task_id": task_id, "error": "No API key configured"},
            )
            self.event_manager.publish_close(task_id)
            return

        from novel2script.llm.openai_provider import OpenAIProvider
        from novel2script.llm.rate_limiter import TokenBucketRateLimiter
        from novel2script.pipeline.orchestrator import PipelineOrchestrator

        rl_config = config.get("rate_limit", {})
        rate_limiter = TokenBucketRateLimiter(
            requests_per_minute=rl_config.get("requests_per_minute", 30),
            tokens_per_minute=rl_config.get("tokens_per_minute", 90000),
            enabled=rl_config.get("enabled", True),
        )

        llm = OpenAIProvider(
            model=llm_config.get("model", "gpt-4o"),
            api_key=api_key,
            api_base=llm_config.get("api_base"),
            temperature=llm_config.get("temperature", 0.3),
            max_tokens=llm_config.get("max_tokens", 4096),
            timeout=llm_config.get("timeout", 120),
            rate_limiter=rate_limiter,
        )

        checkpoint_dir = str(self.tasks_dir / task_id / "checkpoints")

        # Build progress callback closure
        em = self.event_manager

        def _on_progress(stage: str, status: str, message: str) -> None:
            self._update_task(task_id, stage=stage, stage_message=message)
            em.publish(
                task_id,
                f"stage_{status}",
                {"stage": stage, "status": status, "message": message},
            )

        orchestrator = PipelineOrchestrator(
            llm=llm,
            config=config,
            checkpoint_dir=checkpoint_dir,
            progress_callback=_on_progress,
        )

        # Run in background thread
        def _run() -> None:
            try:
                result = orchestrator.run(
                    input_file=input_path,
                    output_dir=output_dir,
                )
                # Count review notes
                review_count = 0
                try:
                    script_path = Path(output_dir) / "script.yaml"
                    if script_path.exists():
                        import yaml
                        with open(script_path, "r", encoding="utf-8") as f:
                            data = yaml.safe_load(f) or {}
                        review_notes = data.get("review_notes", [])
                        review_count = len(review_notes)
                except Exception:
                    pass

                self._update_task(task_id, status="complete", stage="stage7", stage_message="Done")
                em.publish(
                    task_id,
                    "pipeline_complete",
                    {
                        "task_id": task_id,
                        "output_dir": output_dir,
                        "review_count": review_count,
                    },
                )
            except Exception as exc:
                logger.exception("Pipeline failed for task %s", task_id)
                self._update_task(
                    task_id,
                    status="failed",
                    error=str(exc),
                )
                em.publish(
                    task_id,
                    "pipeline_failed",
                    {"task_id": task_id, "error": str(exc)},
                )
            finally:
                em.publish_close(task_id)

        thread = threading.Thread(target=_run, name=f"pipeline-{task_id}", daemon=True)
        thread.start()
        logger.info("Pipeline thread started for task %s", task_id)
