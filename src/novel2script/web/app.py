"""FastAPI application factory for the Novel2Script web interface."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

logger = logging.getLogger(__name__)


def create_app(tasks_dir: str = "./tasks") -> FastAPI:
    """Create and configure the FastAPI application.

    Args:
        tasks_dir: Directory for task storage (uploads, outputs, DB).

    Returns:
        Configured FastAPI instance ready to serve.
    """
    from novel2script.web.sse import EventManager
    from novel2script.web.task_manager import TaskManager

    # Static files directory (relative to this file)
    static_dir = Path(__file__).parent / "static"
    templates_dir = Path(__file__).parent / "templates"

    # Core services
    event_manager = EventManager()
    task_manager = TaskManager(tasks_dir=tasks_dir, event_manager=event_manager)

    # Set event loop on startup (using lifespan when available, on_event as fallback)
    try:
        # Preferred: lifespan context manager (FastAPI 0.93+)
        @asynccontextmanager
        async def _lifespan(app: FastAPI):
            event_manager.set_loop(asyncio.get_running_loop())
            logger.info("Web application started")
            yield
            logger.info("Web application shutting down")

        app = FastAPI(
            title="Novel2Script",
            description="AI-powered novel-to-script conversion web interface",
            version="0.1.0",
            lifespan=_lifespan,
        )
    except TypeError:
        # Fallback: on_event (deprecated but widely supported)
        logger.warning("lifespan not supported, falling back to on_event")
        app = FastAPI(
            title="Novel2Script",
            description="AI-powered novel-to-script conversion web interface",
            version="0.1.0",
        )

        @app.on_event("startup")
        async def _startup() -> None:
            event_manager.set_loop(asyncio.get_running_loop())
            logger.info("Web application started")

    # Store services on app state for route access
    app.state.event_manager = event_manager
    app.state.task_manager = task_manager
    app.state.templates_dir = templates_dir

    # Mount static files
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    # Register routes
    from novel2script.web.routes.pages import router as pages_router
    from novel2script.web.routes.tasks import router as tasks_router
    from novel2script.web.routes.scripts import router as scripts_router
    from novel2script.web.routes.characters import router as characters_router
    from novel2script.web.routes.review import router as review_router

    app.include_router(pages_router)
    app.include_router(tasks_router, prefix="/api")
    app.include_router(scripts_router, prefix="/api")
    app.include_router(characters_router, prefix="/api")
    app.include_router(review_router, prefix="/api")

    return app
