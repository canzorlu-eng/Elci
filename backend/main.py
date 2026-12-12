"""FastAPI application factory. Run with: uvicorn --factory backend.main:create_app"""

import logging

from fastapi import FastAPI

from backend.api.health import router as health_router
from backend.config import Settings, get_settings
from backend.services.health import initial_components

logger = logging.getLogger("elci")


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()
    app = FastAPI(title="Elçi API", version="0.1.0")
    app.state.settings = resolved
    app.state.components = initial_components(ollama_enabled=resolved.ollama_enabled)
    app.include_router(health_router, prefix=resolved.api_prefix)
    logger.info("Elçi API created (prefix=%s)", resolved.api_prefix)
    return app
