"""Loads and cross-validates the İBB vocabulary, intents, routing table and core policies.

A single immutable catalog backs the SLR vocabulary mask (D10), intent/slot
extraction (Step 3.1), department routing (Step 3.4) and the CAG layer (Step 3.6).
"""

from collections import Counter
from collections.abc import Hashable, Iterable, Mapping
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from backend.schemas.catalog import (
    IntentEntry,
    IntentsFile,
    PoliciesFile,
    RouteEntry,
    RoutingFile,
    SignEntry,
    Urgency,
    VocabularyFile,
)

VOCABULARY_FILE = "vocab_ibb.json"
INTENTS_FILE = "intents.json"
ROUTING_FILE = "department_routing.json"
POLICIES_FILE = "cag_core_policies.json"


class MunicipalCatalog(BaseModel):
    model_config = ConfigDict(frozen=True)

    vocabulary: tuple[SignEntry, ...]
    intents: Mapping[str, IntentEntry]
    routes: Mapping[str, RouteEntry]
    policies: PoliciesFile

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        glosses = [sign.gloss for sign in self.vocabulary]
        _require_unique(glosses, "gloss")
        _require_unique([sign.autsl_class_id for sign in self.vocabulary], "autsl_class_id")

        unknown_hints = {
            hint for sign in self.vocabulary for hint in sign.intent_hints
        } - self.intents.keys()
        if unknown_hints:
            raise ValueError(f"intent_hints not defined in intents: {sorted(unknown_hints)}")

        unrouted = {intent.category for intent in self.intents.values()} - self.routes.keys()
        if unrouted:
            raise ValueError(f"categories without a department route: {sorted(unrouted)}")
        self._check_policies(set(glosses))
        return self

    def _check_policies(self, glosses: set[str]) -> None:
        if set(self.policies.categories) != set(self.routes):
            raise ValueError("core policies must cover exactly the routed categories")
        escalating = [g for level in self.policies.escalation_keywords.values() for g in level]
        _require_unique(escalating, "escalation gloss")
        unknown = set(escalating) - glosses
        if unknown:
            raise ValueError(f"escalation glosses not in the vocabulary: {sorted(unknown)}")

    @property
    def escalation(self) -> dict[str, Urgency]:
        """Gloss → the lowest urgency a request containing it may have."""
        return {
            gloss: level
            for level, glosses in self.policies.escalation_keywords.items()
            for gloss in glosses
        }

    @property
    def class_ids(self) -> tuple[int, ...]:
        """Sorted AUTSL/PoET class ids in the vocabulary, for the logit mask (D10)."""
        return tuple(sorted(sign.autsl_class_id for sign in self.vocabulary))

    def sign(self, gloss: str) -> SignEntry | None:
        return next((entry for entry in self.vocabulary if entry.gloss == gloss), None)

    def intent(self, key: str) -> IntentEntry:
        return self.intents[key]

    def route(self, category: str) -> RouteEntry:
        return self.routes[category]


def _require_unique(values: Iterable[Hashable], field: str) -> None:
    duplicates = sorted(str(value) for value, count in Counter(values).items() if count > 1)
    if duplicates:
        raise ValueError(f"duplicate {field}: {duplicates}")


def load_catalog(data_dir: Path, vocabulary_file: str = VOCABULARY_FILE) -> MunicipalCatalog:
    """Read the four JSON files from `data_dir`; raises ValidationError on any inconsistency."""
    vocabulary = VocabularyFile.model_validate_json(_read(data_dir / vocabulary_file))
    intents = IntentsFile.model_validate_json(_read(data_dir / INTENTS_FILE))
    routing = RoutingFile.model_validate_json(_read(data_dir / ROUTING_FILE))
    policies = PoliciesFile.model_validate_json(_read(data_dir / POLICIES_FILE))
    return MunicipalCatalog(
        vocabulary=vocabulary.signs,
        intents=intents.intents,
        routes=routing.routes,
        policies=policies,
    )


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")
