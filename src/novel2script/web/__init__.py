"""Web interface for Novel2Script.

Provides a FastAPI-based web UI for uploading novels, running the
pipeline, reviewing AI-generated notes, and browsing the script output.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional


def create_app(tasks_dir: str = "./tasks"):
    """Create and configure the FastAPI application.

    Args:
        tasks_dir: Directory for storing task data (uploads, outputs, SQLite DB).

    Returns:
        Configured FastAPI application instance.
    """
    from novel2script.web.app import create_app as _create_app

    return _create_app(tasks_dir=tasks_dir)
