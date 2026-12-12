"""Tests for the layered municipal RAG (Roadmap Step 3.6, FR-007).

Real knowledge base and real BM25; the dense search and the cross-encoder are stand-ins, so
these run without the models. tests/integration/test_rag_models.py covers the real ones.
"""

from collections.abc import Sequence
from pathlib import Path

import pytest

from backend.services.intent_slot import extract
from backend.services.kb import KB_FILE, load_kb
from backend.services.municipal_catalog import load_catalog
from backend.services.rag_advanced import (
    RagConfig,
    RagService,
    build_query,
    policy_notes,
    rrf,
)

DATA_DIR = Path("data")
CATALOG = load_catalog(DATA_DIR)
DOCS = load_kb(DATA_DIR / KB_FILE)
DEFAULT = RagConfig()


class FakeDense:
    def __init__(self, ranked: Sequence[str] = ()) -> None:
        self.ranked = list(ranked)
        self.categories: list[str | None] = []

    def search(self, query: str, k: int, category: str | None) -> list[str]:
        self.categories.append(category)
        return self.ranked[:k]


class FakeReranker:
    """Scores passages by how often a marker word appears; counts its calls."""

    def __init__(self, marker: str) -> None:
        self.marker = marker
        self.calls = 0
        self.sizes: list[int] = []

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        self.calls += 1
        self.sizes.append(len(passages))
        return [float(passage.count(self.marker)) for passage in passages]


def _service(
    dense: FakeDense | None = None,
    reranker: FakeReranker | None = None,
    config: RagConfig = DEFAULT,
) -> RagService:
    return RagService(DOCS, CATALOG.policies, dense, reranker, config)


def test_rrf_prefers_ids_both_rankings_agree_on() -> None:
    fused = rrf([["a", "b", "c"], ["c", "a", "d"]], k=60)

    assert [chunk_id for chunk_id, _ in fused] == ["a", "c", "b", "d"]


@pytest.mark.parametrize(
    ("query", "parent"),
    [("İSKİ su kesintisi", "iski_water_outage_01"), ("İGDAŞ doğalgaz", "igdas_heating_01")],
)
def test_exact_keyword_ranks_its_sop_in_the_top_three(query: str, parent: str) -> None:
    result = _service().retrieve(query, category=None)

    assert parent in [hit.parent_id for hit in result.hits]


def test_a_child_hit_returns_the_whole_parent_sop() -> None:
    wallet = next(doc for doc in DOCS if doc.parent_id == "lost_item_wallet_id_01")

    result = _service(FakeDense(["lost_item_wallet_id_01#2"])).retrieve("kimlik", None)

    hit = next(hit for hit in result.hits if hit.parent_id == wallet.parent_id)
    assert hit.text == wallet.parent_text
    assert (hit.department, hit.sla) == (wallet.department, wallet.sla)


def test_reranker_runs_once_and_reorders_to_at_most_three() -> None:
    reranker = FakeReranker("Kimlik")

    result = _service(reranker=reranker).retrieve("kayıp cüzdan kimlik", None)

    assert reranker.calls == 1
    assert len(result.hits) <= 3
    assert result.hits[0].parent_id == "lost_item_wallet_id_01"
    assert result.reranked


def test_reranker_sees_only_the_best_fused_parents() -> None:
    reranker = FakeReranker("su")

    _service(reranker=reranker, config=RagConfig(rerank_parents=2)).retrieve("su yol ışık", None)

    assert reranker.sizes == [2]


def test_reranker_can_be_switched_off() -> None:
    reranker = FakeReranker("Kimlik")

    result = _service(reranker=reranker, config=RagConfig(rerank=False)).retrieve(
        "kayıp cüzdan", None
    )

    assert reranker.calls == 0
    assert not result.reranked


def test_routed_category_filters_every_branch() -> None:
    dense = FakeDense()

    result = _service(dense).retrieve("kayboldu yol su ışık", category="kayip_esya")

    assert dense.categories == ["kayip_esya"]
    assert result.hits
    assert {hit.category for hit in result.hits} == {"kayip_esya"}


def test_routed_category_always_returns_its_sop_even_without_a_match() -> None:
    result = _service().retrieve("xyzzy", category="sokak_hayvani")

    assert [hit.parent_id for hit in result.hits] == ["stray_animal_01"]


@pytest.mark.parametrize("category", [None, "genel"])
def test_general_or_unknown_category_searches_everything(category: str | None) -> None:
    dense = FakeDense()

    _service(dense).retrieve("su", category=category)

    assert dense.categories == [None]


def test_policy_notes_come_from_memory_for_the_routed_category() -> None:
    notes = policy_notes(CATALOG.policies, "acil_tehlike")

    assert any("112" in note for note in notes)
    assert notes[-1] == "Gerekli bilgi: konum."


def test_demo_phrase_expands_to_a_clean_turkish_query() -> None:
    common = extract(["CUZDAN", "KIMLIK", "YOK", "DUN"], CATALOG)

    assert build_query(common, CATALOG) == "Kayıp eşya. Dün cüzdan ve kimlik kayboldu."


def test_unknown_request_query_is_its_description() -> None:
    common = extract(["EVET"], CATALOG)

    assert build_query(common, CATALOG) == common.description


def test_result_reports_its_query_and_time() -> None:
    result = _service().retrieve("su arızası", None)

    assert result.query == "su arızası"
    assert result.rag_ms >= 0
