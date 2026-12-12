"""Confirmed glosses → a DRAFT request and the citizen's confirmation question (FR-006–008).

Step 3.8 version: intent and slot extraction, then table-first routing. Step 3.7 adds the
Dataset #6 classifier and the RAG/CAG context as concurrent branches. The draft is only
stored; nothing is final until the citizen confirms and staff approves.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime

from backend.schemas.catalog import SignRole
from backend.schemas.request import ServiceRequest
from backend.schemas.request_api import (
    CitizenConfirmation,
    Classification,
    DraftCreate,
    DraftLatency,
    DraftResponse,
)
from backend.services.intent_slot import extract
from backend.services.municipal_catalog import MunicipalCatalog
from backend.services.request_lifecycle import new_request_id
from backend.services.router_dept import route_request

MS_PER_SECOND = 1000.0
PICTOGRAM_ROLES = frozenset({SignRole.TOPIC, SignRole.PLACE, SignRole.TIME, SignRole.URGENCY})


def _pictograms(glosses: list[str], catalog: MunicipalCatalog) -> list[str]:
    signs = [s for g in glosses if (s := catalog.sign(g)) is not None]
    return list(dict.fromkeys(s.icon for s in signs if s.role in PICTOGRAM_ROLES))


def draft_request(
    body: DraftCreate, catalog: MunicipalCatalog
) -> tuple[ServiceRequest, DraftResponse]:
    started = time.perf_counter()
    common = extract(body.glosses, catalog, location=body.location)
    routing = route_request(common.intent, catalog)
    request = ServiceRequest(
        id=new_request_id(),
        created_at=datetime.now(UTC).isoformat(timespec="seconds"),
        status="DRAFT",
        source_glosses=common.source_glosses,
        turkish_summary=common.description,
        intent=common.intent,
        category=routing.category,
        department=routing.department,
        urgency=common.urgency,
        location=common.location,
        duration=common.duration,
    )
    response = DraftResponse(
        request_id=request.id,
        common_schema=common,
        classification=Classification(
            category=routing.category,
            department=routing.department,
            suggested_urgency=common.urgency,
            routing_source=routing.source,
        ),
        citizen_confirmation=CitizenConfirmation(
            question_tr=f"{common.description} Doğru mu?",
            pictograms=_pictograms(body.glosses, catalog),
        ),
        latency_ms=DraftLatency(
            orchestrator_ms=round((time.perf_counter() - started) * MS_PER_SECOND, 1)
        ),
    )
    return request, response
