"""Confirmed glosses → a DRAFT request, its confirmation question and staff context (FR-006–008).

Stages run in order, each timed: intent/slot extraction → table-first routing → RAG + CAG.
Routing takes microseconds and the RAG about 70 ms, so running them concurrently would gain
nothing. If the RAG fails, the draft is still returned, flagged `degraded: ["rag"]`, never
a 500. The draft is only stored: nothing is final until the citizen confirms and staff
approves.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from typing import Protocol

from backend.schemas.catalog import SignRole
from backend.schemas.request import CommonRequest, ServiceRequest
from backend.schemas.request_api import (
    CitizenConfirmation,
    Classification,
    DraftCreate,
    DraftLatency,
    DraftResponse,
)
from backend.services.intent_slot import extract
from backend.services.municipal_catalog import MunicipalCatalog
from backend.services.rag_advanced import RagResult, build_query
from backend.services.request_lifecycle import new_request_id
from backend.services.router_dept import Routing, route_request

logger = logging.getLogger("elci.orchestrator")

MS_PER_SECOND = 1000.0
PICTOGRAM_ROLES = frozenset({SignRole.TOPIC, SignRole.PLACE, SignRole.TIME, SignRole.URGENCY})


class Retriever(Protocol):
    def retrieve(self, query: str, category: str | None) -> RagResult: ...


def _pictograms(glosses: list[str], catalog: MunicipalCatalog) -> list[str]:
    signs = [s for g in glosses if (s := catalog.sign(g)) is not None]
    return list(dict.fromkeys(s.icon for s in signs if s.role in PICTOGRAM_ROLES))


def _context(rag: Retriever, query: str, category: str) -> RagResult | None:
    try:
        return rag.retrieve(query, category)
    except Exception:  # any RAG failure must leave the draft usable
        logger.exception("RAG failed; drafting without staff context")
        return None


def _stored(common: CommonRequest, routing: Routing, rag: RagResult | None) -> ServiceRequest:
    hits = rag.hits if rag else ()
    references = tuple({"parent_id": hit.parent_id, "score": hit.score} for hit in hits)
    return ServiceRequest(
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
        rag_references=references or None,
    )


def draft_request(
    body: DraftCreate, catalog: MunicipalCatalog, rag: Retriever
) -> tuple[ServiceRequest, DraftResponse]:
    started = time.perf_counter()
    common = extract(body.glosses, catalog, location=body.location)
    routing = route_request(common.intent, catalog)
    context = _context(rag, build_query(common, catalog), routing.category)
    request = _stored(common, routing, context)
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
        rag_context=list(context.hits) if context else [],
        cag_policy_notes=list(context.notes) if context else [],
        degraded=[] if context else ["rag"],
        latency_ms=DraftLatency(
            orchestrator_ms=round((time.perf_counter() - started) * MS_PER_SECOND, 1),
            rag_ms=context.rag_ms if context else None,
        ),
    )
    return request, response
