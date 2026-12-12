"""Local dense search (ChromaDB + multilingual MiniLM) and the cross-encoder reranker.

Everything loads from `models/` and `data/chroma/`; nothing is downloaded at runtime
(HF_HUB_OFFLINE=1, `local_files_only`). ChromaDB telemetry is off, and the collection has
no embedding function of its own, so Chroma never fetches its default model: vectors are
always computed here.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import chromadb
from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import CrossEncoder, SentenceTransformer

from backend.services.kb import Chunk

EMBEDDINGS_DIR = Path("embeddings")
RERANKER_DIR = Path("reranker")
CHROMA_DIR = Path("chroma")
COLLECTION = "ibb_municipal_kb"
WEIGHTS_FILE = "model.safetensors"


def _require_model(path: Path) -> str:
    if not (path / WEIGHTS_FILE).exists():
        raise FileNotFoundError(f"{path / WEIGHTS_FILE} missing (run `make fetch-models`)")
    return str(path)


def load_embedder(models_dir: Path) -> SentenceTransformer:
    path = _require_model(models_dir / EMBEDDINGS_DIR)
    return SentenceTransformer(path, device="cpu", local_files_only=True)


def embed(model: SentenceTransformer, texts: Sequence[str]) -> list[list[float]]:
    vectors = model.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True)
    return [[float(value) for value in row] for row in vectors]


def chroma_client(path: Path) -> ClientAPI:
    return chromadb.PersistentClient(
        path=str(path), settings=ChromaSettings(anonymized_telemetry=False)
    )


def write_index(client: ClientAPI, chunks: Sequence[Chunk], vectors: list[list[float]]) -> None:
    """Replace the collection with these chunks (a rebuild, never an append)."""
    if COLLECTION in [collection.name for collection in client.list_collections()]:
        client.delete_collection(COLLECTION)
    collection = client.create_collection(
        COLLECTION, embedding_function=None, metadata={"hnsw:space": "cosine"}
    )
    collection.add(
        ids=[chunk.chunk_id for chunk in chunks],
        embeddings=vectors,  # type: ignore[arg-type]
        documents=[chunk.text for chunk in chunks],
        metadatas=[{"parent_id": c.parent_id, "category": c.category} for c in chunks],
    )


class ChromaDense:
    def __init__(self, collection: Collection, model: SentenceTransformer) -> None:
        self._collection = collection
        self._model = model

    def search(self, query: str, k: int, category: str | None) -> list[str]:
        where: Any = {"category": category} if category else None
        result = self._collection.query(
            query_embeddings=embed(self._model, [query]),  # type: ignore[arg-type]
            n_results=k,
            where=where,
            include=[],
        )
        return list(result["ids"][0])


def load_dense(data_dir: Path, models_dir: Path, expected_ids: set[str]) -> ChromaDense:
    """Open the built index; refuse one that no longer matches the knowledge base."""
    model = load_embedder(models_dir)
    path = data_dir / CHROMA_DIR
    if not path.exists():
        raise FileNotFoundError(f"{path} missing (run `make build-index`)")
    collection = chroma_client(path).get_collection(COLLECTION, embedding_function=None)
    if set(collection.get(include=[])["ids"]) != expected_ids:
        raise ValueError("the dense index is stale (run `make build-index`)")
    return ChromaDense(collection, model)


class CrossEncoderReranker:
    def __init__(self, model: CrossEncoder) -> None:
        self._model = model

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        scores = self._model.predict([(query, passage) for passage in passages])
        return [float(score) for score in scores]


def load_reranker(models_dir: Path) -> CrossEncoderReranker:
    path = _require_model(models_dir / RERANKER_DIR)
    return CrossEncoderReranker(CrossEncoder(path, device="cpu", local_files_only=True))
