"""Confirmed glosses → a DRAFT request, its confirmation question and staff context (FR-006–008).

Stages run in order, each timed: intent/slot extraction → table-first routing (the category
classifier is asked only when no intent was found) → RAG + CAG.
Routing takes microseconds and the RAG about 70 ms, so running them concurrently would gain
nothing. If the RAG fails, the draft is still returned, flagged `degraded: ["rag"]`, never
a 500. When the client asks (`use_llm`) and the local LLM is loaded, the sentence is then
polished (Step 4.5); retrieval and routing always use the rule-based sentence, and a failed or
rejected polish keeps it, flagged `degraded: ["llm"]`. When the signs read more than one way,
up to two other readings are offered; the citizen's pick comes back as `intent`. The draft is
only stored: nothing is final until the citizen confirms and staff approves.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from backend.schemas.catalog import SignRole
from backend.schemas.request import CommonRequest, ServiceRequest
from backend.schemas.request_api import (
    Alternative,
    CitizenConfirmation,
    Classification,
    DraftCreate,
    DraftLatency,
    DraftResponse,
)
from backend.services.intent_slot import OTHER, PolishedSentence, alternatives, extract, polish
from backend.services.llm_ollama import LlmOutcome, StructuredLlm
from backend.services.municipal_catalog import MunicipalCatalog
from backend.services.rag_advanced import RagResult, build_query
from backend.services.request_lifecycle import new_request_id
from backend.services.router_dept import Routing, Suggestion, route_request

logger = logging.getLogger("elci.orchestrator")

MS_PER_SECOND = 1000.0
PICTOGRAM_ROLES = frozenset({SignRole.TOPIC, SignRole.PLACE, SignRole.TIME, SignRole.URGENCY})


class Retriever(Protocol):
    def retrieve(self, query: str, category: str | None) -> RagResult: ...


class Suggester(Protocol):
    def suggest(self, text: str) -> Suggestion: ...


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
    # The whole SOP is kept, so staff reading the request later see what the citizen's
    # draft was grounded on.
    references = tuple(hit.model_dump() for hit in rag.hits) if rag else ()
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


@dataclass(frozen=True)
class Orchestrator:
    catalog: MunicipalCatalog
    rag: Retriever
    classifier: Suggester | None
    min_confidence: float
    llm: StructuredLlm | None = None

    def _polish(
        self, common: CommonRequest, asked: bool
    ) -> tuple[CommonRequest, LlmOutcome[PolishedSentence] | None]:
        if not asked or self.llm is None:
            return common, None
        return polish(common, self.catalog, self.llm)

    def _route(self, common: CommonRequest, query: str) -> tuple[Routing, float | None]:
        asks = common.intent == OTHER and self.classifier is not None
        suggestion = self.classifier.suggest(query) if asks and self.classifier else None
        routing = route_request(common.intent, self.catalog, suggestion, self.min_confidence)
        used = routing.source == "classifier" and suggestion is not None
        return routing, suggestion.confidence if used and suggestion else None

    def draft(self, body: DraftCreate) -> tuple[ServiceRequest, DraftResponse]:
        started = time.perf_counter()
        common = extract(body.glosses, self.catalog, location=body.location, intent=body.intent)
        offered = alternatives(common, self.catalog, chosen=body.intent is not None)
        query = build_query(common, self.catalog)
        routing, confidence = self._route(common, query)
        context = _context(self.rag, query, routing.category)
        common, polished = self._polish(common, body.use_llm)
        request = _stored(common, routing, context)
        failed = [] if context else ["rag"]
        response = DraftResponse(
            request_id=request.id,
            common_schema=common,
            classification=Classification(
                category=routing.category,
                department=routing.department,
                suggested_urgency=common.urgency,
                routing_source=routing.source,
                confidence=confidence,
            ),
            citizen_confirmation=CitizenConfirmation(
                question_tr=f"{common.description} Doğru mu?",
                pictograms=_pictograms(body.glosses, self.catalog),
                alternatives=[Alternative(intent=i, sentence_tr=text) for i, text in offered],
            ),
            rag_context=list(context.hits) if context else [],
            cag_policy_notes=list(context.notes) if context else [],
            degraded=[*failed, "llm"] if polished and polished.error else failed,
            latency_ms=DraftLatency(
                orchestrator_ms=round((time.perf_counter() - started) * MS_PER_SECOND, 1),
                rag_ms=context.rag_ms if context else None,
                llm_ms=polished.llm_ms if polished else None,
            ),
        )
        return request, response
