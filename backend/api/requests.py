"""Request lifecycle API: draft, citizen-confirm, staff-approve, list (FR-008, API_SPEC §3–4)."""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Callable
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import APIRouter, Path, Query, Request

from backend.api.errors import ApiError
from backend.db.repositories import DraftEvent, insert_draft_event
from backend.db.request_repository import (
    apply_transition,
    get_request,
    insert_request,
    list_requests,
)
from backend.schemas.request import ServiceRequest, StaffEdits, Status
from backend.schemas.request_api import CitizenAnswer, DraftCreate, DraftResponse, RequestList
from backend.services.municipal_catalog import MunicipalCatalog
from backend.services.orchestrator import Orchestrator
from backend.services.request_lifecycle import LifecycleError, citizen_confirm, staff_approve

router = APIRouter(prefix="/requests", tags=["requests"])
logger = logging.getLogger("elci.requests")
RequestIdPath = Annotated[str, Path(pattern=r"^req_[0-9a-f]{32}$")]
MAX_LIST = 200
DEFAULT_LIST = 50


def _db(request: Request) -> FilePath:
    path: FilePath = request.app.state.settings.database_path
    return path


def _catalog(request: Request) -> MunicipalCatalog:
    catalog: MunicipalCatalog = request.app.state.catalog
    return catalog


def _not_found() -> ApiError:
    return ApiError(404, "REQUEST_NOT_FOUND", "Talep bulunamadı.")


def _transition(
    request: Request, request_id: str, change: Callable[[ServiceRequest], ServiceRequest]
) -> ServiceRequest:
    try:
        updated = apply_transition(_db(request), request_id, change)
    except LifecycleError as error:
        raise ApiError(409, error.code, error.message_tr) from error
    if updated is None:
        raise _not_found()
    return updated


def _resolve_edits(edits: StaffEdits, catalog: MunicipalCatalog) -> StaffEdits:
    """A new category must exist; its department follows unless staff set one too."""
    if edits.category is None:
        return edits
    if edits.category not in catalog.routes:
        raise ApiError(422, "UNKNOWN_CATEGORY", "Bilinmeyen kategori.")
    department = edits.department or catalog.route(edits.category).department
    return edits.model_copy(update={"department": department})


@router.post("/draft", status_code=201, response_model=DraftResponse)
def create_draft(body: DraftCreate, request: Request) -> DraftResponse:
    orchestrator: Orchestrator = request.app.state.orchestrator
    if body.intent is not None and body.intent not in orchestrator.catalog.intents:
        raise ApiError(422, "UNKNOWN_INTENT", "Bilinmeyen talep türü.")
    stored, response = orchestrator.draft(body)
    insert_request(_db(request), stored)
    latency = response.latency_ms
    try:
        insert_draft_event(
            _db(request),
            DraftEvent(latency.orchestrator_ms, rag_ms=latency.rag_ms, llm_ms=latency.llm_ms),
        )
    except sqlite3.Error:
        # Timings are for the dashboard; losing one must not fail the citizen.
        logger.exception("draft timing insert failed")
    return response


@router.get("", response_model=RequestList)
def list_by_status(
    request: Request,
    status: Status = "APPROVED",
    limit: Annotated[int, Query(ge=1, le=MAX_LIST)] = DEFAULT_LIST,
) -> RequestList:
    return RequestList(items=list_requests(_db(request), status=status, limit=limit))


@router.get("/{request_id}", response_model=ServiceRequest)
def read_one(request_id: RequestIdPath, request: Request) -> ServiceRequest:
    found = get_request(_db(request), request_id)
    if found is None:
        raise _not_found()
    return found


@router.post("/{request_id}/citizen-confirm", response_model=ServiceRequest)
def confirm(request_id: RequestIdPath, body: CitizenAnswer, request: Request) -> ServiceRequest:
    return _transition(request, request_id, lambda r: citizen_confirm(r, confirmed=body.confirmed))


@router.post("/{request_id}/staff-approve", response_model=ServiceRequest)
def approve(request_id: RequestIdPath, body: StaffEdits, request: Request) -> ServiceRequest:
    edits = _resolve_edits(body, _catalog(request))
    return _transition(request, request_id, lambda r: staff_approve(r, edits))
