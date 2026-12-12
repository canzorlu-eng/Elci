"""Retrieval quality and speed on the 30-query set (Roadmap Steps 3.6 and 5.1).

Three settings, each asked every query once after a warm-up:

- **dense only:** the vector index alone, no category routing, parents in hit order;
- **hybrid:** BM25 + dense fused by RRF, routed to the query's category, no reranker;
- **full pipeline** (production): hybrid, then the cross-encoder reranks the top parents.

The queries are Claude-written (`claude_synthetic_draft`), so the numbers show that the
pipeline works; they are not a measure of real-world quality.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from backend.config import Settings
from backend.schemas.metrics import LatencySummary, RagSetting, RagSnapshot
from backend.services.kb import KB_FILE, chunk_kb, load_kb
from backend.services.municipal_catalog import MunicipalCatalog
from backend.services.rag_advanced import RagService
from backend.services.rag_setup import rag_config
from backend.services.stats import summarize_latency, wilson
from backend.services.vector_store import ChromaDense, load_dense, load_reranker
from ml.eval_metrics import mrr_at_k, recall_at_k

MODEL_NAME = "rag_hybrid_rerank"
QUERIES_FILE = "eval/rag_queries.jsonl"
K = 3
MS_PER_SECOND = 1000.0

Retrieve = Callable[[str, str | None], list[str]]  # (query, category) → parent ids, best first


@dataclass(frozen=True)
class Query:
    text: str
    category: str | None
    expected: str


def load_queries(settings: Settings) -> list[Query]:
    lines = (settings.data_dir / QUERIES_FILE).read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line.strip()]
    return [Query(row["query"], row["category"], row["expected_parent_id"]) for row in rows]


def score_setting(name: str, retrieve: Retrieve, queries: Sequence[Query]) -> RagSetting:
    retrieve(queries[0].text, queries[0].category)  # warm-up, not timed
    rankings, timings = [], []
    for query in queries:
        started = time.perf_counter()
        rankings.append(retrieve(query.text, query.category))
        timings.append((time.perf_counter() - started) * MS_PER_SECOND)
    expected = [query.expected for query in queries]
    hits = round(recall_at_k(rankings, expected, K) * len(queries))
    return RagSetting(
        name=name,
        recall_at_3=wilson(hits, len(queries)),
        mrr_at_3=mrr_at_k(rankings, expected, K),
        rag_ms=summarize_latency(timings) or LatencySummary(n=0, p50=0, p95=0),
    )


def _dense_only(dense: ChromaDense, parent_of: dict[str, str], candidates: int) -> Retrieve:
    def retrieve(query: str, _category: str | None) -> list[str]:
        parents = [parent_of[chunk_id] for chunk_id in dense.search(query, candidates, None)]
        return list(dict.fromkeys(parents))[:K]

    return retrieve


def _service(service: RagService) -> Retrieve:
    def retrieve(query: str, category: str | None) -> list[str]:
        return [hit.parent_id for hit in service.retrieve(query, category).hits]

    return retrieve


def evaluate(settings: Settings, catalog: MunicipalCatalog) -> RagSnapshot:
    docs = load_kb(settings.data_dir / KB_FILE)
    chunks = chunk_kb(docs)
    dense = load_dense(settings.data_dir, settings.models_dir, {c.chunk_id for c in chunks})
    reranker = load_reranker(settings.models_dir)
    config = rag_config(settings)
    queries = load_queries(settings)
    settings_scored = [
        score_setting(
            "dense only",
            _dense_only(dense, {c.chunk_id: c.parent_id for c in chunks}, config.candidates),
            queries,
        ),
        score_setting(
            "hybrid (BM25 + dense, RRF)",
            _service(RagService(docs, catalog.policies, dense, None, config)),
            queries,
        ),
        score_setting(
            "full pipeline (+ cross-encoder rerank)",
            _service(RagService(docs, catalog.policies, dense, reranker, config)),
            queries,
        ),
    ]
    return RagSnapshot(
        eval_set=f"{len(queries)} Claude-written queries with one expected SOP each",
        settings=settings_scored,
    )
