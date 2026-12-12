"""Tests for the request state machine (Roadmap Step 3.8, FR-008, CLAUDE.md rule 3)."""

import pytest

from backend.schemas.catalog import Urgency
from backend.schemas.request import ServiceRequest, StaffEdits
from backend.services.request_lifecycle import (
    LifecycleError,
    citizen_confirm,
    new_request_id,
    staff_approve,
)


def _draft(**overrides: object) -> ServiceRequest:
    fields: dict[str, object] = {
        "id": new_request_id(),
        "created_at": "2026-12-12T10:00:00+00:00",
        "status": "DRAFT",
        "source_glosses": ("CUZDAN", "DUN"),
        "turkish_summary": "Dün cüzdan kayboldu.",
        "intent": "lost_item",
        "category": "kayip_esya",
        "department": "Kayıp Eşya Bürosu",
        "urgency": Urgency.MEDIUM,
        "location": None,
        "duration": "since_yesterday",
    }
    return ServiceRequest.model_validate({**fields, **overrides})


def test_citizen_yes_confirms_and_no_rejects() -> None:
    draft = _draft()

    confirmed = citizen_confirm(draft, confirmed=True)
    refused = citizen_confirm(draft, confirmed=False)

    assert (confirmed.status, confirmed.citizen_confirmed) == ("CITIZEN_CONFIRMED", True)
    assert (refused.status, refused.citizen_confirmed) == ("REJECTED", False)
    assert draft.status == "DRAFT"  # the input is never modified


def test_citizen_can_only_answer_a_draft_once() -> None:
    confirmed = citizen_confirm(_draft(), confirmed=True)

    with pytest.raises(LifecycleError) as raised:
        citizen_confirm(confirmed, confirmed=False)

    assert raised.value.code == "INVALID_TRANSITION"


def test_staff_cannot_approve_before_the_citizen_confirms() -> None:
    with pytest.raises(LifecycleError) as raised:
        staff_approve(_draft(), StaffEdits())

    assert raised.value.code == "CITIZEN_CONFIRMATION_REQUIRED"


@pytest.mark.parametrize(
    ("confirmed", "code"), [(False, "REQUEST_REJECTED"), (True, "ALREADY_APPROVED")]
)
def test_rejected_or_approved_requests_cannot_be_approved(confirmed: bool, code: str) -> None:
    request = citizen_confirm(_draft(), confirmed=confirmed)
    if confirmed:
        request = staff_approve(request, StaffEdits())

    with pytest.raises(LifecycleError) as raised:
        staff_approve(request, StaffEdits())

    assert raised.value.code == code


def test_approval_without_edits_keeps_the_suggestion() -> None:
    approved = staff_approve(citizen_confirm(_draft(), confirmed=True), StaffEdits())

    assert (approved.status, approved.staff_approved, approved.staff_edited) == (
        "APPROVED",
        True,
        False,
    )
    assert approved.department == "Kayıp Eşya Bürosu"


def test_staff_edits_are_applied_and_flagged() -> None:
    confirmed = citizen_confirm(_draft(), confirmed=True)

    approved = staff_approve(
        confirmed, StaffEdits(urgency=Urgency.HIGH, location="Kadıköy İskelesi")
    )

    assert approved.urgency == Urgency.HIGH
    assert approved.location == "Kadıköy İskelesi"
    assert approved.staff_edited


def test_an_edit_equal_to_the_suggestion_is_not_an_edit() -> None:
    confirmed = citizen_confirm(_draft(), confirmed=True)

    approved = staff_approve(confirmed, StaffEdits(department="Kayıp Eşya Bürosu"))

    assert not approved.staff_edited


def test_request_ids_are_unique_and_url_safe() -> None:
    ids = {new_request_id() for _ in range(100)}

    assert len(ids) == 100
    assert all(i.startswith("req_") and i[4:].isalnum() for i in ids)
