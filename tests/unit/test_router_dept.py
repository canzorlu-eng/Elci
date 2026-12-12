"""Tests for department routing (Roadmap Step 3.4, FR-007)."""

from pathlib import Path

import pytest

from backend.services.municipal_catalog import load_catalog
from backend.services.router_dept import Suggestion, route_request

CATALOG = load_catalog(Path("data"))


@pytest.mark.parametrize("intent", sorted(set(CATALOG.intents) - {"other"}))
def test_every_intent_routes_through_the_table(intent: str) -> None:
    routing = route_request(intent, CATALOG)

    category = CATALOG.intent(intent).category
    assert routing.category == category
    assert routing.department == CATALOG.route(category).department
    assert routing.source == "intent"


@pytest.mark.parametrize(
    ("intent", "department"),
    [("lost_item", "Kayıp Eşya Bürosu"), ("water_issue", "İSKİ"), ("danger_report", "AKOM")],
)
def test_known_routes(intent: str, department: str) -> None:
    assert route_request(intent, CATALOG).department == department


def test_table_wins_over_a_conflicting_classifier() -> None:
    routing = route_request("lost_item", CATALOG, Suggestion("su_tesisat", 0.99))

    assert routing.department == "Kayıp Eşya Bürosu"
    assert routing.source == "intent"


def test_confident_classifier_routes_an_unclear_request() -> None:
    routing = route_request("other", CATALOG, Suggestion("su_tesisat", 0.8))

    assert routing.department == "İSKİ"
    assert routing.source == "classifier"


@pytest.mark.parametrize(
    "suggestion", [None, Suggestion("su_tesisat", 0.2), Suggestion("not_a_category", 0.99)]
)
def test_unclear_request_without_a_usable_suggestion_goes_to_beyaz_masa(
    suggestion: Suggestion | None,
) -> None:
    routing = route_request("other", CATALOG, suggestion)

    assert routing.category == "genel"
    assert routing.department == "Beyaz Masa"
    assert routing.source == "fallback"
