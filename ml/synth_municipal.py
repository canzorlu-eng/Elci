"""Curate the Claude-written municipal training texts (Roadmap Step 3.2): `make synth-ds6`.

Claude Code writes `data/ds6/synthetic_raw.jsonl` (`{"text", "category"}` per line) during
development; nothing is generated at runtime. This script checks every row and writes the
usable ones to `data/ds6/synthetic.jsonl`, each tagged `claude_synthetic_draft` until a
person has reviewed it. A row is dropped, with its reason logged, when:

- its category is not a routed category, its text is not 10–300 characters, or a field is
  missing;
- it repeats an earlier row after Turkish-aware normalization;
- it repeats a text from the category test set (knowledge-base windows and RAG eval
  queries), so the test set stays unseen;
- it looks like personal data: a phone or ID number, an email, or a street address.

It also writes a seeded 10% sample to `ml/reports/synthetic_spotcheck.md` for review by hand.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from backend.services.kb import KB_FILE, load_kb
from backend.services.municipal_catalog import load_catalog
from backend.services.text_tr import normalize_tr

logger = logging.getLogger("elci.synth")

SOURCE_TAG = "claude_synthetic_draft"
RAW_FILE = Path("ds6/synthetic_raw.jsonl")
CURATED_FILE = Path("ds6/synthetic.jsonl")
RAG_QUERIES = Path("eval/rag_queries.jsonl")
SPOTCHECK_REPORT = Path("ml/reports/synthetic_spotcheck.md")
MIN_CHARS, MAX_CHARS = 10, 300
SPOTCHECK_FRACTION = 0.1
SEED = 0

_PII = (
    ("phone number", re.compile(r"\b0?5\d{2}[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b")),
    ("id number", re.compile(r"\b\d{11}\b")),
    ("email", re.compile(r"\S+@\S+\.\S+")),
    ("street address", re.compile(r"\bNo\s*[:.]?\s*\d+", re.IGNORECASE)),
    (
        "street address",
        re.compile(r"\b[A-ZÇĞİÖŞÜ]\w+ (?:Sokak|Sokağı|Caddesi|Cadde|Bulvarı)\b(?:\s+\d+)?"),
    ),
)


@dataclass(frozen=True)
class SyntheticRow:
    id: str
    text: str
    category: str
    source: str = SOURCE_TAG


@dataclass(frozen=True)
class Rejected:
    line: int
    text: str
    reason: str


@dataclass(frozen=True)
class Curated:
    rows: tuple[SyntheticRow, ...]
    rejected: tuple[Rejected, ...]


def pii_reason(text: str) -> str | None:
    return next((kind for kind, pattern in _PII if pattern.search(text)), None)


def _problem(record: dict[str, Any], categories: set[str]) -> str | None:
    text, category = record.get("text"), record.get("category")
    if not isinstance(text, str) or not isinstance(category, str):
        return "schema: needs string text and category"
    if category not in categories:
        return f"unknown category {category!r}"
    if not MIN_CHARS <= len(text.strip()) <= MAX_CHARS:
        return f"length outside {MIN_CHARS}–{MAX_CHARS}"
    return pii_reason(text)


def _row_id(text: str) -> str:
    return (
        "syn_" + hashlib.sha1(normalize_tr(text).encode(), usedforsecurity=False).hexdigest()[:10]
    )


def curate(
    records: Iterable[dict[str, Any]], categories: set[str], held_out: Iterable[str]
) -> Curated:
    test_texts = {normalize_tr(text) for text in held_out}
    seen: set[str] = set()
    rows: list[SyntheticRow] = []
    rejected: list[Rejected] = []
    for line, record in enumerate(records, start=1):
        text = str(record.get("text", ""))
        reason = _problem(record, categories)
        key = normalize_tr(text)
        if reason is None and key in test_texts:
            reason = "in the test set"
        if reason is None and key in seen:
            reason = "duplicate"
        if reason is not None:
            rejected.append(Rejected(line, text, reason))
            continue
        seen.add(key)
        rows.append(SyntheticRow(_row_id(text), text.strip(), str(record["category"])))
    return Curated(tuple(rows), tuple(rejected))


def spot_check(rows: Sequence[SyntheticRow]) -> list[SyntheticRow]:
    count = math.ceil(len(rows) * SPOTCHECK_FRACTION)
    picked = np.random.default_rng(SEED).choice(len(rows), size=count, replace=False)
    return sorted((rows[int(i)] for i in picked), key=lambda row: row.id)


def held_out_category_texts(data_dir: Path) -> list[tuple[str, str]]:
    """The category test set: KB example windows and RAG eval queries, with categories."""
    docs = load_kb(data_dir / KB_FILE)
    category_of = {doc.parent_id: doc.category for doc in docs}
    windows = [(window, doc.category) for doc in docs for window in doc.windows]
    lines = (data_dir / RAG_QUERIES).read_text(encoding="utf-8").splitlines()
    queries = [json.loads(line) for line in lines if line.strip()]
    return windows + [(q["query"], category_of[q["expected_parent_id"]]) for q in queries]


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _spotcheck_markdown(sample: Sequence[SyntheticRow], total: int) -> str:
    rows = "\n".join(f"| `{r.id}` | {r.category} | {r.text} | |" for r in sample)
    return (
        "# Synthetic municipal texts — spot check\n\n"
        f"A seeded {SPOTCHECK_FRACTION:.0%} sample ({len(sample)} of {total}) of "
        f"`data/{CURATED_FILE}` for review by hand (Roadmap Step 3.2). Mark each row OK or "
        f"fix it in `data/{RAW_FILE}` and rerun `make synth-ds6`. Rows stay tagged "
        f"`{SOURCE_TAG}` until reviewed.\n\n"
        "| id | category | text | OK? |\n|---|---|---|---|\n"
        f"{rows}\n"
    )


def main(data_dir: Path = Path("data")) -> Curated:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    categories = set(load_catalog(data_dir).routes)
    held_out = [text for text, _ in held_out_category_texts(data_dir)]
    curated = curate(_read_jsonl(data_dir / RAW_FILE), categories, held_out)
    for rejected in curated.rejected:
        logger.warning("line %d dropped (%s): %s", rejected.line, rejected.reason, rejected.text)
    with (data_dir / CURATED_FILE).open("w", encoding="utf-8") as handle:
        for row in curated.rows:
            handle.write(json.dumps(row.__dict__, ensure_ascii=False) + "\n")
    SPOTCHECK_REPORT.write_text(
        _spotcheck_markdown(spot_check(curated.rows), len(curated.rows)), encoding="utf-8"
    )
    logger.info("kept %d rows, dropped %d", len(curated.rows), len(curated.rejected))
    return curated


if __name__ == "__main__":
    main()
