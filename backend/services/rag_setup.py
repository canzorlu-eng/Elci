"""Builds the RAG service at startup and reports how much of it is available (Step 3.6).

The CAG rules and BM25 always load (they are plain files in data/). Dense search and the
reranker need the built index and the downloaded models; without them the service still
answers from BM25 and `rag_hybrid_reranker` is reported as not loaded or in error.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from chromadb.errors import ChromaError

from backend.config import Settings
from backend.schemas.health import ComponentState
from backend.services.kb import KB_FILE, chunk_kb, load_kb
from backend.services.municipal_catalog import MunicipalCatalog
from backend.services.rag_advanced import RagConfig, RagService
from backend.services.vector_store import (
    ChromaDense,
    CrossEncoderReranker,
    load_dense,
    load_reranker,
)

logger = logging.getLogger("elci.rag")


@dataclass(frozen=True)
class RagSetup:
    service: RagService
    state: ComponentState


def rag_config(settings: Settings) -> RagConfig:
    return RagConfig(
        candidates=settings.rag_candidates,
        rerank_parents=settings.rag_rerank_parents,
        top_k=settings.rag_top_k,
        rrf_k=settings.rag_rrf_k,
        rerank=settings.rag_rerank_enabled,
    )


def load_rag(settings: Settings, catalog: MunicipalCatalog) -> RagSetup:
    docs = load_kb(settings.data_dir / KB_FILE)
    dense: ChromaDense | None = None
    reranker: CrossEncoderReranker | None = None
    state = ComponentState.READY
    try:
        expected = {chunk.chunk_id for chunk in chunk_kb(docs)}
        dense = load_dense(settings.data_dir, settings.models_dir, expected)
        if settings.rag_rerank_enabled:
            reranker = load_reranker(settings.models_dir)
    except FileNotFoundError as missing:
        logger.warning("RAG runs on BM25 only: %s", missing)
        state = ComponentState.NOT_LOADED
    except (OSError, ValueError, ChromaError):
        logger.exception("RAG dense index or reranker failed to load; BM25 only")
        state = ComponentState.ERROR
    if state is not ComponentState.READY:
        dense, reranker = None, None
    service = RagService(docs, catalog.policies, dense, reranker, rag_config(settings))
    return RagSetup(service, state)
