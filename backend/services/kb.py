"""İBB knowledge base: SOP documents and their retrievable chunks (Roadmap Step 3.5).

Each SOP (the parent) is split into children: its title, each sentence of its text, and its
example citizen phrasings ("windows"). Every child starts with a contextual header
`[Birim | Konu | SLA]`, so a short sentence still says which office it belongs to.
Children are what search matches; the parent SOP is what staff reads (sentence-window →
parent-doc).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.schemas.catalog import Key, Urgency
from backend.services.text_tr import normalize_tr

KB_FILE = Path("kb/sops.jsonl")
# Turkish is agglutinative: cüzdan / cüzdanım / cüzdanımı all share their first five
# letters, so a fixed-length prefix is a cheap, robust stemmer for keyword search.
TOKEN_PREFIX = 5
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_WORD = re.compile(r"\w+")

Text = Annotated[str, Field(min_length=1)]


class KbDoc(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    parent_id: Annotated[str, Field(pattern=r"^[a-z0-9_]+$")]
    category: Key
    department: Text
    default_urgency: Urgency
    sla: Text
    source: Text
    title: Text
    parent_text: Text
    windows: tuple[Text, ...] = ()


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    parent_id: str
    category: str
    text: str


def load_kb(path: Path) -> tuple[KbDoc, ...]:
    docs: list[KbDoc] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            docs.append(KbDoc.model_validate_json(line))
        except ValidationError as error:
            raise ValueError(f"{path} line {number}: {error}") from error
    duplicates = [pid for pid, n in Counter(d.parent_id for d in docs).items() if n > 1]
    if duplicates:
        raise ValueError(f"duplicate parent_id in {path}: {sorted(duplicates)}")
    return tuple(docs)


def sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_END.split(text) if part.strip()]


def _header(doc: KbDoc) -> str:
    return f"[{doc.department} | {doc.title} | SLA: {doc.sla}]"


def chunk_doc(doc: KbDoc) -> list[Chunk]:
    pieces = [doc.title, *sentences(doc.parent_text), *doc.windows]
    header = _header(doc)
    return [
        Chunk(f"{doc.parent_id}#{index}", doc.parent_id, doc.category, f"{header} {piece}")
        for index, piece in enumerate(pieces)
    ]


def chunk_kb(docs: Sequence[KbDoc]) -> list[Chunk]:
    return [chunk for doc in docs for chunk in chunk_doc(doc)]


def tokenize(text: str) -> list[str]:
    return [word[:TOKEN_PREFIX] for word in _WORD.findall(normalize_tr(text))]
