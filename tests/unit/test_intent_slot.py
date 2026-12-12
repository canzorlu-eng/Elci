"""Tests for gloss → Common Request Schema extraction (Roadmap Step 3.1, FR-006)."""

from pathlib import Path

import pytest

from backend.schemas.catalog import Urgency
from backend.services.intent_slot import OTHER, TEMPLATES, extract
from backend.services.municipal_catalog import load_catalog

CATALOG = load_catalog(Path("data"))


def test_demo_phrase_becomes_a_lost_item_report_since_yesterday() -> None:
    request = extract(["CUZDAN", "KIMLIK", "YOK", "DUN"], CATALOG)

    assert request.intent == "lost_item"
    assert request.duration == "since_yesterday"
    assert request.description == "Dün cüzdan ve kimlik kayboldu."
    assert request.urgency == Urgency.MEDIUM
    assert request.source_glosses == ("CUZDAN", "KIMLIK", "YOK", "DUN")
    assert request.location is None
    assert request.missing_slots == ("location",)


def test_given_location_fills_the_slot() -> None:
    request = extract(["CUZDAN", "DUN"], CATALOG, location="  Kadıköy ")

    assert request.location == "Kadıköy"
    assert request.missing_slots == ()


def test_unknown_glosses_give_other_without_invented_slots() -> None:
    request = extract(["BILINMEYEN", "EVET"], CATALOG)

    assert request.intent == "other"
    assert request.duration is None
    assert request.location is None
    assert request.missing_slots == ()
    assert request.description == "Seçilen işaretler: BILINMEYEN ve evet."


def test_shared_hints_split_the_vote() -> None:
    assert extract(["PARA", "YOK", "KIRA"], CATALOG).intent == "social_support"
    assert extract(["PARA", "CUZDAN"], CATALOG).intent == "lost_item"


def test_ties_are_broken_by_the_signs_own_hint_order() -> None:
    assert extract(["PARA"], CATALOG).intent == "lost_item"


@pytest.mark.parametrize(
    ("glosses", "urgency"),
    [
        (["YOL"], Urgency.MEDIUM),
        (["YOL", "ACELE"], Urgency.HIGH),
        (["ISIK", "TEHLIKE"], Urgency.CRITICAL),
        (["KAZA"], Urgency.CRITICAL),
        (["CUZDAN", "HASTA"], Urgency.HIGH),
        (["ACELE", "TEHLIKE"], Urgency.CRITICAL),
    ],
)
def test_urgency_is_the_route_default_raised_to_escalation_floors(
    glosses: list[str], urgency: Urgency
) -> None:
    assert extract(glosses, CATALOG).urgency == urgency


def test_danger_sign_alone_is_a_danger_report() -> None:
    request = extract(["TEHLIKE"], CATALOG)

    assert request.intent == "danger_report"
    assert request.description == "Tehlike var."


def test_place_signs_are_described_not_used_as_an_address() -> None:
    request = extract(["ISIK", "YOK", "EV"], CATALOG)

    assert request.intent == "lighting_issue"
    assert request.description == "Işık arızalı. Yer: ev."
    assert request.location is None


def test_time_signs_without_a_duration_meaning_set_none() -> None:
    assert extract(["MUSLUK", "YARIN"], CATALOG).duration is None


def test_every_intent_has_a_description_template() -> None:
    assert set(TEMPLATES) | {OTHER} == set(CATALOG.intents)


def test_empty_glosses_are_refused() -> None:
    with pytest.raises(ValueError, match="gloss"):
        extract([], CATALOG)
