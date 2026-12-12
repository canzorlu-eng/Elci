"""Tests for service_requests storage (Roadmap Step 3.8, DATA_MODEL §3)."""

from pathlib import Path

import pytest

from backend.db.request_repository import (
    apply_transition,
    get_request,
    insert_request,
    list_requests,
)
from backend.db.sqlite import init_db
from backend.schemas.catalog import Urgency
from backend.schemas.request import ServiceRequest
from backend.services.request_lifecycle import LifecycleError, citizen_confirm, new_request_id


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "elci.db"
    init_db(path)
    return path


def _draft(created_at: str = "2026-12-12T10:00:00+00:00", **overrides: object) -> ServiceRequest:
    fields: dict[str, object] = {
        "id": new_request_id(),
        "created_at": created_at,
        "status": "DRAFT",
        "source_glosses": ("CUZDAN", "KIMLIK"),
        "turkish_summary": "Cüzdan ve kimlik kayboldu.",
        "intent": "lost_item",
        "category": "kayip_esya",
        "department": "Kayıp Eşya Bürosu",
        "urgency": Urgency.MEDIUM,
        "rag_references": ({"parent_id": "sop_1", "score": 0.9},),
    }
    return ServiceRequest.model_validate({**fields, **overrides})


def test_a_request_round_trips_unchanged(db: Path) -> None:
    draft = _draft(location="Kadıköy")

    insert_request(db, draft)

    assert get_request(db, draft.id) == draft


def test_unknown_id_is_none(db: Path) -> None:
    assert get_request(db, new_request_id()) is None
    assert apply_transition(db, new_request_id(), lambda r: r) is None


def test_list_filters_by_status_newest_first(db: Path) -> None:
    old, new = _draft("2026-12-12T09:00:00+00:00"), _draft("2026-12-12T11:00:00+00:00")
    other = _draft(status="APPROVED", citizen_confirmed=True, staff_approved=True)
    for request in (old, new, other):
        insert_request(db, request)

    drafts = list_requests(db, status="DRAFT", limit=10)

    assert [r.id for r in drafts] == [new.id, old.id]
    assert list_requests(db, status="DRAFT", limit=1) == [new]


def test_transition_is_saved(db: Path) -> None:
    draft = _draft()
    insert_request(db, draft)

    saved = apply_transition(db, draft.id, lambda r: citizen_confirm(r, confirmed=True))

    assert saved is not None
    assert get_request(db, draft.id) == saved
    assert saved.status == "CITIZEN_CONFIRMED"


def test_failed_transition_leaves_the_row_untouched(db: Path) -> None:
    draft = _draft()
    insert_request(db, draft)
    apply_transition(db, draft.id, lambda r: citizen_confirm(r, confirmed=False))

    with pytest.raises(LifecycleError):
        apply_transition(db, draft.id, lambda r: citizen_confirm(r, confirmed=True))

    stored = get_request(db, draft.id)
    assert stored is not None
    assert stored.status == "REJECTED"
