"""Department routing: deterministic table first, classifier as fallback (Step 3.4, FR-007).

A request with a known intent is routed through `intents.json` → `department_routing.json`;
the classifier can never override that. Only an `other` request (no intent could be read
from the signs) asks the Dataset #6 classifier, and only a confident suggestion for a known
category is used. Everything else goes to the general Beyaz Masa desk for staff to sort.
Routing is advisory until staff approves it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from backend.schemas.catalog import Urgency
from backend.services.municipal_catalog import MunicipalCatalog

FALLBACK_CATEGORY = "genel"
DEFAULT_MIN_CONFIDENCE = 0.5

RoutingSource = Literal["intent", "classifier", "fallback"]


@dataclass(frozen=True)
class Suggestion:
    """A classifier's category (already mapped to our category keys) and its confidence."""

    category: str
    confidence: float


@dataclass(frozen=True)
class Routing:
    category: str
    department: str
    default_urgency: Urgency
    source: RoutingSource


def _routing(catalog: MunicipalCatalog, category: str, source: RoutingSource) -> Routing:
    route = catalog.route(category)
    return Routing(category, route.department, route.default_urgency, source)


def route_request(
    intent: str,
    catalog: MunicipalCatalog,
    suggestion: Suggestion | None = None,
    min_confidence: float = DEFAULT_MIN_CONFIDENCE,
) -> Routing:
    category = catalog.intent(intent).category
    if category != FALLBACK_CATEGORY:
        return _routing(catalog, category, "intent")
    usable = (
        suggestion is not None
        and suggestion.confidence >= min_confidence
        and suggestion.category in catalog.routes
    )
    if usable and suggestion is not None:
        return _routing(catalog, suggestion.category, "classifier")
    return _routing(catalog, FALLBACK_CATEGORY, "fallback")
