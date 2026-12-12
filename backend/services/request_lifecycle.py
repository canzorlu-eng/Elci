"""Request state machine: DRAFT → CITIZEN_CONFIRMED → APPROVED, or REJECTED (FR-008).

Nothing is saved as a Beyaz Masa request without two explicit human steps (CLAUDE.md rule 3):
the citizen confirms the draft, then staff approves it, optionally correcting it. Each
transition returns a new record; the input is never modified. Invalid transitions raise
`LifecycleError` with a code the API turns into a 409.
"""

from __future__ import annotations

import uuid

from backend.schemas.request import ServiceRequest, StaffEdits

EDITABLE = ("category", "department", "urgency", "location")


class LifecycleError(Exception):
    def __init__(self, code: str, message_tr: str) -> None:
        super().__init__(message_tr)
        self.code = code
        self.message_tr = message_tr


def new_request_id() -> str:
    return f"req_{uuid.uuid4().hex}"


def citizen_confirm(request: ServiceRequest, *, confirmed: bool) -> ServiceRequest:
    if request.status != "DRAFT":
        raise LifecycleError("INVALID_TRANSITION", "Bu talep için yanıt zaten verildi.")
    if not confirmed:
        return request.model_copy(update={"status": "REJECTED"})
    return request.model_copy(update={"status": "CITIZEN_CONFIRMED", "citizen_confirmed": True})


def _refuse_approval(request: ServiceRequest) -> None:
    if request.status == "DRAFT":
        raise LifecycleError(
            "CITIZEN_CONFIRMATION_REQUIRED", "Vatandaş onayı olmadan talep kaydedilemez."
        )
    if request.status == "REJECTED":
        raise LifecycleError("REQUEST_REJECTED", "Vatandaş bu talebi reddetti.")
    if request.status == "APPROVED":
        raise LifecycleError("ALREADY_APPROVED", "Bu talep zaten kaydedildi.")


def staff_approve(request: ServiceRequest, edits: StaffEdits) -> ServiceRequest:
    _refuse_approval(request)
    changes = {
        field: value
        for field in EDITABLE
        if (value := getattr(edits, field)) is not None and value != getattr(request, field)
    }
    return request.model_copy(
        update={
            **changes,
            "status": "APPROVED",
            "staff_approved": True,
            "staff_edited": bool(changes),
        }
    )
