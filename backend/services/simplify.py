"""Staff reply → short plain-Turkish sentences + pictogram keys (Roadmap Step 4.2, FR-009).

Deterministic on purpose: a deaf citizen reads the result, so every sentence must come from
what staff actually said. Sentences are cut at sentence ends and clause commas, and a clause
longer than `MAX_WORDS` is cut once more before a connector ("ama", "çünkü", …). Pictograms
come from `data/reply_pictograms.json` keyword rules, in order of first mention.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.services.text_tr import capitalize_tr, lower_tr

RULES_FILE = Path("reply_pictograms.json")
MAX_WORDS = 10
MAX_PICTOGRAMS = 4
MIN_PART_WORDS = 3
CONNECTORS = frozenset({"ama", "fakat", "ancak", "çünkü", "ve", "veya", "yani"})

_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
_CLAUSE_BREAK = re.compile(r"[,;:]\s+")
_EDGE_PUNCTUATION = ".,;:…-–— "
_WORD = re.compile(r"[^\W\d_]+")

IconKey = Annotated[str, Field(pattern=r"^[a-z_]{1,32}$")]


class PictogramRule(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    icon: IconKey
    prefixes: tuple[str, ...]
    words: tuple[str, ...]

    @property
    def stems(self) -> tuple[str, ...]:
        return self.prefixes + self.words

    @model_validator(mode="after")
    def _lowercase_single_words(self) -> Self:
        for stem in self.stems:
            if not stem or stem != lower_tr(stem) or not _WORD.fullmatch(stem):
                raise ValueError(f"stems must be lowercase single words: {stem!r}")
        return self

    def matches(self, word: str) -> bool:
        return word in self.words or word.startswith(self.prefixes)


class _RulesFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    meta: dict[str, str]
    rules: tuple[PictogramRule, ...]


@dataclass(frozen=True)
class Simplified:
    sentences: tuple[str, ...]
    pictograms: tuple[str, ...]


def load_pictogram_rules(data_dir: Path) -> tuple[PictogramRule, ...]:
    path = data_dir / RULES_FILE
    parsed = _RulesFile.model_validate(json.loads(path.read_text(encoding="utf-8")))
    icons = [rule.icon for rule in parsed.rules]
    duplicates = sorted({icon for icon in icons if icons.count(icon) > 1})
    if duplicates:
        raise ValueError(f"{path}: duplicate pictogram rules for {duplicates}")
    return parsed.rules


def _finish(clause: str) -> str:
    """Capitalize and end with one mark; a question or exclamation keeps its own."""
    body = clause.strip(_EDGE_PUNCTUATION)
    if not body:
        return ""
    mark = body[-1] if body[-1] in "?!" else "."
    return capitalize_tr(body.rstrip("?!") + mark)


def _cut_at_connector(words: list[str]) -> list[list[str]]:
    """Split before the connector nearest the middle, if both halves stay readable."""
    if len(words) <= MAX_WORDS:
        return [words]
    cuts = [
        index
        for index in range(MIN_PART_WORDS, len(words) - MIN_PART_WORDS + 1)
        if lower_tr(words[index]) in CONNECTORS
    ]
    if not cuts:
        return [words]
    cut = min(cuts, key=lambda index: abs(index - len(words) / 2))
    return _cut_at_connector(words[:cut]) + _cut_at_connector(words[cut:])


def split_sentences(text: str) -> tuple[str, ...]:
    clauses = [
        clause
        for sentence in _SENTENCE_END.split(text.strip())
        for clause in _CLAUSE_BREAK.split(sentence)
    ]
    pieces = [
        " ".join(part)
        for clause in clauses
        for part in _cut_at_connector(clause.strip(_EDGE_PUNCTUATION).split())
    ]
    return tuple(sentence for sentence in (_finish(piece) for piece in pieces) if sentence)


def pictograms_for(text: str, rules: tuple[PictogramRule, ...]) -> tuple[str, ...]:
    found: list[str] = []
    for word in _WORD.findall(lower_tr(text)):
        icon = next((rule.icon for rule in rules if rule.matches(word)), None)
        if icon is not None and icon not in found:
            found = [*found, icon]
        if len(found) == MAX_PICTOGRAMS:
            break
    return tuple(found)


def simplify(text: str, rules: tuple[PictogramRule, ...]) -> Simplified:
    return Simplified(sentences=split_sentences(text), pictograms=pictograms_for(text, rules))
