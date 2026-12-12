"""FastAPI application factory. Run with: uvicorn --factory backend.main:create_app"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI

from backend.api.catalog import router as catalog_router
from backend.api.errors import install_error_handlers
from backend.api.health import router as health_router
from backend.api.metrics import router as metrics_router
from backend.api.requests import router as requests_router
from backend.api.sign import router as sign_router
from backend.api.speech import router as speech_router
from backend.config import Settings, get_settings
from backend.db.sqlite import init_db
from backend.schemas.health import ComponentState
from backend.services.classifier_ds6 import setup_classifier
from backend.services.health import initial_components
from backend.services.llm_ollama import setup_llm
from backend.services.municipal_catalog import load_catalog
from backend.services.orchestrator import Orchestrator
from backend.services.rag_setup import load_rag
from backend.services.reply_store import ReplyStore
from backend.services.sign_recognition import RecognitionPolicy, SignRecognizer, SlrPredictor
from backend.services.simplify import load_pictogram_rules
from backend.services.slr_poet import ARCHIVE_NAME, load_slr
from backend.services.stt_whisper import setup_transcriber

logger = logging.getLogger("elci")


def _startup(app: FastAPI) -> None:
    """Prepare the database and load the models once; /health reports each part."""
    settings: Settings = app.state.settings
    components = dict(app.state.components)
    try:
        init_db(settings.database_path)
        components["sqlite"] = ComponentState.READY
    except sqlite3.Error:
        logger.exception("database bootstrap failed")
        components["sqlite"] = ComponentState.ERROR

    catalog = load_catalog(settings.data_dir, settings.vocabulary_file)
    app.state.catalog = catalog
    components["cag_cache"] = ComponentState.READY  # core policies validated with the catalog
    rag = load_rag(settings, catalog)
    components["rag_hybrid_reranker"] = rag.state
    classifier, components["ds6_classifier"] = setup_classifier(settings.models_dir, catalog.routes)
    app.state.llm, components["ollama_qwen35"] = setup_llm(settings)
    app.state.orchestrator = Orchestrator(
        catalog, rag.service, classifier, settings.ds6_min_confidence, app.state.llm
    )
    signs = {entry.autsl_class_id: entry for entry in catalog.vocabulary}
    policy = RecognitionPolicy.from_settings(settings)
    app.state.recognizer_factory = lambda slr: SignRecognizer(slr, signs, policy)
    app.state.reply_rules = load_pictogram_rules(settings.data_dir)
    app.state.transcriber, components["whisper"] = setup_transcriber(settings)

    archive = settings.models_dir / ARCHIVE_NAME
    if archive.exists():
        try:
            slr: SlrPredictor = load_slr(archive, catalog.class_ids)
            app.state.recognizer = app.state.recognizer_factory(slr)
            components["slr_model"] = ComponentState.READY
        except (OSError, RuntimeError, ValueError):
            logger.exception("SLR model failed to load from %s", archive)
            components["slr_model"] = ComponentState.ERROR
    else:
        logger.warning("SLR archive missing: %s (run `python -m ml.export_poet`)", archive)
    app.state.components = components


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    _startup(app)
    llm = app.state.llm  # close the client this startup opened, whatever replaced it later
    yield
    if llm is not None:
        llm.close()


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()
    app = FastAPI(title="Elçi API", version="0.1.0", lifespan=_lifespan)
    state: Any = app.state
    state.settings = resolved
    state.components = initial_components(ollama_enabled=resolved.ollama_enabled)
    state.recognizer = None
    state.transcriber = None
    state.llm = None
    state.replies = ReplyStore(
        ttl_s=resolved.speech_reply_ttl_s, max_per_request=resolved.speech_max_replies
    )
    install_error_handlers(app)
    app.include_router(health_router, prefix=resolved.api_prefix)
    app.include_router(sign_router, prefix=resolved.api_prefix)
    app.include_router(requests_router, prefix=resolved.api_prefix)
    app.include_router(catalog_router, prefix=resolved.api_prefix)
    app.include_router(speech_router, prefix=resolved.api_prefix)
    app.include_router(metrics_router, prefix=resolved.api_prefix)
    logger.info("Elçi API created (prefix=%s)", resolved.api_prefix)
    return app
