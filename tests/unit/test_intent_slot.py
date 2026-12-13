"""Tests for gloss → Common Request Schema extraction (Roadmap Step 3.1, FR-006)."""

from pathlib import Path

import pytest

from backend.schemas.catalog import Urgency
from backend.services.intent_slot import OTHER, TEMPLATES, alternatives, extract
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
    assert request.description == "Evimde ışık yanmıyor."
    assert request.location is None


@pytest.mark.parametrize(
    ("glosses", "description"),
    [
        (["EV", "YARDIM"], "Evim için sosyal yardıma ihtiyacım var."),
        (["YARDIM"], "Sosyal yardıma ihtiyacım var."),
        (["KIRA", "YARDIM"], "Kira konusunda sosyal yardıma ihtiyacım var."),
        (["KOPRU"], "Köprü ile ilgili bir sorun var."),
        (["KOPRU", "KOTU"], "Köprü kötü durumda."),
        (["ISIK"], "Işık ile ilgili aydınlatma sorunu var."),
        (["ISIK", "HATA"], "Işık arızalı."),
        (["CUZDAN", "DUN", "OKUL"], "Dün okulda cüzdan kayboldu."),
        (["VERGI"], "Vergi ile ilgili ödeme konusunda yardım istiyorum."),
    ],
)
def test_the_sentence_says_only_what_was_signed_in_plain_turkish(
    glosses: list[str], description: str
) -> None:
    assert extract(glosses, CATALOG).description == description


def test_a_sign_that_does_not_fit_the_intent_is_kept_not_dropped() -> None:
    request = extract(["KOPRU", "PARA"], CATALOG)

    assert request.intent == "road_damage"
    assert request.description == "Köprü ile ilgili bir sorun var. Ayrıca: para."


def test_an_unclear_mix_offers_other_readings_to_choose_from() -> None:
    offered = alternatives(extract(["KOPRU", "PARA"], CATALOG), CATALOG)

    assert offered == (
        ("lost_item", "Para kayboldu. Ayrıca: köprü."),
        ("payment_tax", "Para ile ilgili ödeme konusunda yardım istiyorum. Ayrıca: köprü."),
    )


def test_a_clear_request_offers_no_other_readings() -> None:
    assert alternatives(extract(["CUZDAN", "KIMLIK", "YOK", "DUN"], CATALOG), CATALOG) == ()
    assert alternatives(extract(["EVET"], CATALOG), CATALOG) == ()


def test_a_chosen_intent_overrides_the_vote() -> None:
    request = extract(["KOPRU", "PARA"], CATALOG, intent="payment_tax")

    assert request.intent == "payment_tax"
    assert request.description == "Para ile ilgili ödeme konusunda yardım istiyorum. Ayrıca: köprü."
    assert alternatives(request, CATALOG, chosen=True) == ()


def test_a_chosen_intent_with_no_matching_sign_still_reads_as_turkish() -> None:
    request = extract(["KOPRU"], CATALOG, intent="lost_item")

    assert request.description == "Kayıp eşya konusunda yardım istiyorum. Ayrıca: köprü."


def test_an_unknown_chosen_intent_is_refused() -> None:
    with pytest.raises(ValueError, match="intent"):
        extract(["KOPRU"], CATALOG, intent="no_such_intent")


def test_time_signs_without_a_duration_meaning_set_none() -> None:
    assert extract(["MUSLUK", "YARIN"], CATALOG).duration is None


def test_every_intent_has_a_description_template() -> None:
    assert set(TEMPLATES) | {OTHER} == set(CATALOG.intents)


def test_empty_glosses_are_refused() -> None:
    with pytest.raises(ValueError, match="gloss"):
        extract([], CATALOG)
