"""Build the dense knowledge-base index (Roadmap Step 3.5). Run with `make build-index`.

Reads data/kb/sops.jsonl, cuts it into contextual chunks, embeds them with the local
multilingual MiniLM, and replaces the ChromaDB collection in data/chroma/. BM25 needs no
build step: the backend rebuilds it from the same file at startup in milliseconds.
"""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

from backend.services.kb import KB_FILE, chunk_kb, load_kb
from backend.services.vector_store import (
    CHROMA_DIR,
    chroma_client,
    embed,
    load_embedder,
    write_index,
)

logger = logging.getLogger("elci.build_index")


def build(data_dir: Path, models_dir: Path) -> int:
    chunks = chunk_kb(load_kb(data_dir / KB_FILE))
    vectors = embed(load_embedder(models_dir), [chunk.text for chunk in chunks])
    write_index(chroma_client(data_dir / CHROMA_DIR), chunks, vectors)
    return len(chunks)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--models-dir", type=Path, default=Path("models"))
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    started = time.perf_counter()
    count = build(args.data_dir, args.models_dir)
    logger.info("indexed %d chunks in %.1fs", count, time.perf_counter() - started)


if __name__ == "__main__":
    main()
