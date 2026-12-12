"""Request lifecycle API bodies and responses (API_SPEC §3–4)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.schemas.catalog import GlossId, Key, Urgency
from backend.schemas.rag import RagHit
from backend.schemas.request import CommonRequest, Location, ServiceRequest
from backend.schemas.sign import PlainId

MAX_GLOSSES = 20  # one request is a few signs; anything longer is not a Push-to-Sign session


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class DraftCreate(_Strict):
    session_id: PlainId
    glosses: Annotated[list[GlossId], Field(min_length=1, max_length=MAX_GLOSSES)]
    location: Location | None = None
    use_llm: bool = False  # P2: polish the sentence with the local LLM if it is loaded


class Classification(_Strict):
    category: Key
    department: str
    suggested_urgency: Urgency
    routing_source: Literal["intent", "classifier", "fallback"]
    confidence: Annotated[float, Field(ge=0, le=1)] | None = None
    advisory_only: Literal[True] = True


class CitizenConfirmation(_Strict):
    question_tr: str
    pictograms: list[Key]


class DraftLatency(_Strict):
    orchestrator_ms: Annotated[float, Field(ge=0)]
    rag_ms: Annotated[float, Field(ge=0)] | None = None  # None when the RAG stage failed
    llm_ms: Annotated[float, Field(ge=0)] | None = None  # None when the LLM was not asked


class DraftResponse(_Strict):
    request_id: str
    status: Literal["DRAFT"] = "DRAFT"
    common_schema: CommonRequest
    classification: Classification
    citizen_confirmation: CitizenConfirmation
    rag_context: list[RagHit] = Field(default_factory=list)
    cag_policy_notes: list[str] = Field(default_factory=list)
    degraded: list[Literal["rag", "llm"]] = Field(default_factory=list)  # stages that failed
    latency_ms: DraftLatency


class CitizenAnswer(_Strict):
    confirmed: bool


class RequestList(_Strict):
    items: list[ServiceRequest]
