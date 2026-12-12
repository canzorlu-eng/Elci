"""RAG with the real embedder, ChromaDB index and cross-encoder (Roadmap Steps 3.5–3.6).

The fallback tests always run. The model tests need `make fetch-models` and skip otherwise;
they build their own index in a temporary data dir, never touching data/chroma/.
"""

import json
from pathlib import Path

import pytest

from backend.config import Settings
from backend.schemas.health import ComponentState
from backend.services.kb import KB_FILE, chunk_kb, load_kb
from backend.services.municipal_catalog import load_catalog
from backend.services.rag_setup import load_rag
from backend.services.vector_store import CHROMA_DIR, EMBEDDINGS_DIR, RERANKER_DIR, load_dense
from ml import build_index

DATA_DIR = Path("data")
MODELS_DIR = Path("models")
CATALOG = load_catalog(DATA_DIR)
EVAL_QUERIES = DATA_DIR / "eval" / "rag_queries.jsonl"
MIN_RECALL_AT_3 = 0.9

needs_models = pytest.mark.skipif(
    not all(
        (MODELS_DIR / d / "model.safetensors").exists() for d in (EMBEDDINGS_DIR, RERANKER_DIR)
    ),
    reason="embedding/reranker models not downloaded (make fetch-models)",
)


def _data_dir(tmp_path: Path) -> Path:
    (tmp_path / KB_FILE).parent.mkdir(parents=True)
    (tmp_path / KB_FILE).write_bytes((DATA_DIR / KB_FILE).read_bytes())
    return tmp_path


def test_missing_models_fall_back_to_bm25(tmp_path: Path) -> None:
    setup = load_rag(Settings(models_dir=tmp_path), CATALOG)

    result = setup.service.retrieve("İSKİ su kesintisi", None)

    assert setup.state is ComponentState.NOT_LOADED
    assert result.hits[0].parent_id == "iski_water_outage_01"
    assert not result.reranked


@needs_models
def test_missing_index_falls_back_to_bm25(tmp_path: Path) -> None:
    setup = load_rag(Settings(data_dir=_data_dir(tmp_path)), CATALOG)

    assert setup.state is ComponentState.NOT_LOADED


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data_dir = _data_dir(tmp_path_factory.mktemp("rag"))
    build_index.main(["--data-dir", str(data_dir), "--models-dir", str(MODELS_DIR)])
    return data_dir


@needs_models
def test_built_index_holds_every_chunk(built: Path) -> None:
    expected = {chunk.chunk_id for chunk in chunk_kb(load_kb(built / KB_FILE))}

    dense = load_dense(built, MODELS_DIR, expected)

    assert dense.search("İSKİ su kesintisi", 3, None)[0].startswith("iski_water_outage_01#")
    assert all(c.startswith("lost_item_") for c in dense.search("cüzdan", 5, "kayip_esya"))


@needs_models
def test_index_that_no_longer_matches_the_kb_is_refused(built: Path) -> None:
    with pytest.raises(ValueError, match="stale"):
        load_dense(built, MODELS_DIR, {"lost_item_wallet_id_01#0"})


@needs_models
def test_full_pipeline_finds_the_expected_sop_for_the_eval_queries(built: Path) -> None:
    setup = load_rag(Settings(data_dir=built), CATALOG)
    rows = [json.loads(line) for line in EVAL_QUERIES.read_text(encoding="utf-8").splitlines()]

    found = [
        row["expected_parent_id"]
        in [hit.parent_id for hit in setup.service.retrieve(row["query"], row["category"]).hits]
        for row in rows
    ]

    assert setup.state is ComponentState.READY
    assert len(rows) == 30
    assert sum(found) / len(rows) >= MIN_RECALL_AT_3


@needs_models
def test_broken_index_is_an_error_not_a_crash(tmp_path: Path) -> None:
    data_dir = _data_dir(tmp_path)
    (data_dir / CHROMA_DIR).mkdir()  # exists, but holds no collection

    setup = load_rag(Settings(data_dir=data_dir), CATALOG)

    assert setup.state is ComponentState.ERROR
    assert setup.service.retrieve("su", None).hits
