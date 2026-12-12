"""Layered municipal RAG: routing → hybrid search → parent docs → rerank, plus CAG (Step 3.6).

1. **Query routing + gloss expansion** (`build_query`): the intent's Turkish label in front
   of the request description; the routed category filters every search branch.
2. **Hybrid search:** dense (ChromaDB, `vector_store.py`) and BM25 over contextual chunks,
   fused with Reciprocal Rank Fusion.
3. **Sentence-window → parent-doc:** matched chunks are replaced by their whole SOP.
4. **Cross-encoder rerank** of the parent candidates, keeping the top `top_k`.
5. **CAG:** the routed category's core rules, read from memory (`policy_notes`).

Dense search and the reranker are optional: without them the service answers from BM25
alone, and `/health` reports the RAG as not ready.
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Protocol

from rank_bm25 import BM25Okapi

from backend.schemas.catalog import PoliciesFile
from backend.schemas.rag import RagHit
from backend.schemas.request import CommonRequest
from backend.services.kb import Chunk, KbDoc, chunk_kb, tokenize
from backend.services.municipal_catalog import MunicipalCatalog
from backend.services.router_dept import FALLBACK_CATEGORY

MS_PER_SECOND = 1000.0
OTHER_INTENT = "other"


class DenseSearch(Protocol):
    def search(self, query: str, k: int, category: str | None) -> list[str]: ...


class Reranker(Protocol):
    def score(self, query: str, passages: Sequence[str]) -> list[float]: ...


@dataclass(frozen=True)
class RagConfig:
    candidates: int = 10  # chunks per search branch
    rerank_parents: int = 3  # best fused parent SOPs sent to the cross-encoder (p95 < 100 ms)
    top_k: int = 3
    rrf_k: int = 60
    rerank: bool = True


@dataclass(frozen=True)
class RagResult:
    query: str
    hits: tuple[RagHit, ...]
    notes: tuple[str, ...]
    reranked: bool
    rag_ms: float


def rrf(rankings: Iterable[Sequence[str]], k: int) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion; ties keep the order in which ids were first seen."""
    scores: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] += 1 / (k + rank)
    return sorted(scores.items(), key=lambda pair: -pair[1])


def build_query(common: CommonRequest, catalog: MunicipalCatalog) -> str:
    if common.intent == OTHER_INTENT:
        return common.description
    return f"{catalog.intent(common.intent).label_tr}. {common.description}"


def policy_notes(policies: PoliciesFile, category: str) -> tuple[str, ...]:
    rules = policies.categories[category]
    required = f"Gerekli bilgi: {', '.join(rules.mandatory_fields)}."
    return (*rules.notes, required) if rules.mandatory_fields else rules.notes


class Bm25Index:
    def __init__(self, chunks: Sequence[Chunk]) -> None:
        self._chunks = list(chunks)
        self._bm25 = BM25Okapi([tokenize(chunk.text) for chunk in self._chunks])

    def search(self, query: str, k: int, category: str | None) -> list[str]:
        scores = self._bm25.get_scores(tokenize(query))
        ranked = sorted(
            (
                (float(score), chunk.chunk_id)
                for score, chunk in zip(scores, self._chunks, strict=True)
                if score > 0 and category in (None, chunk.category)
            ),
            key=lambda pair: -pair[0],
        )
        return [chunk_id for _, chunk_id in ranked[:k]]


class RagService:
    def __init__(
        self,
        docs: Sequence[KbDoc],
        policies: PoliciesFile,
        dense: DenseSearch | None,
        reranker: Reranker | None,
        config: RagConfig,
    ) -> None:
        chunks = chunk_kb(docs)
        self._docs = {doc.parent_id: doc for doc in docs}
        self._parent_of = {chunk.chunk_id: chunk.parent_id for chunk in chunks}
        self._bm25 = Bm25Index(chunks)
        self._policies = policies
        self._dense = dense
        self._reranker = reranker if config.rerank else None
        self._config = config

    def retrieve(self, query: str, category: str | None) -> RagResult:
        started = time.perf_counter()
        scope = None if category in (None, FALLBACK_CATEGORY) else category
        parents = self._candidates(query, scope)
        hits, reranked = self._rank(query, parents)
        notes = policy_notes(self._policies, category) if category else ()
        elapsed = (time.perf_counter() - started) * MS_PER_SECOND
        return RagResult(query, hits, notes, reranked, round(elapsed, 1))

    def _candidates(self, query: str, scope: str | None) -> list[tuple[str, float]]:
        k = self._config.candidates
        branches = [self._bm25.search(query, k, scope)]
        if self._dense is not None:
            branches.insert(0, self._dense.search(query, k, scope))
        best: dict[str, float] = {}
        for chunk_id, score in rrf(branches, self._config.rrf_k):
            best.setdefault(self._parent_of[chunk_id], score)
        if scope is not None:  # query routing: the routed office's SOPs are always candidates
            for parent_id, doc in self._docs.items():
                if doc.category == scope:
                    best.setdefault(parent_id, 0.0)
        return list(best.items())

    def _rank(
        self, query: str, parents: list[tuple[str, float]]
    ) -> tuple[tuple[RagHit, ...], bool]:
        reranked = self._reranker is not None and len(parents) > 0
        if self._reranker is not None and parents:
            parents = parents[: self._config.rerank_parents]
            texts = [self._docs[parent_id].parent_text for parent_id, _ in parents]
            scores = self._reranker.score(query, texts)
            parents = sorted(
                zip((p for p, _ in parents), scores, strict=True), key=lambda pair: -pair[1]
            )
        return tuple(self._hit(p, s) for p, s in parents[: self._config.top_k]), reranked

    def _hit(self, parent_id: str, score: float) -> RagHit:
        doc = self._docs[parent_id]
        return RagHit(
            parent_id=parent_id,
            title=doc.title,
            department=doc.department,
            category=doc.category,
            sla=doc.sla,
            text=doc.parent_text,
            score=round(score, 4),
        )
