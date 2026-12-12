"""Common Request Schema: the bridge from signed glosses to municipal routing (DATA_MODEL §1)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.schemas.catalog import GlossId, Key, Urgency

Duration = Literal["since_yesterday", "since_a_while", "for_hours", "for_minutes"]
MAX_LOCATION = 200


class CommonRequest(BaseModel):
    """What the citizen asked for, before classification and routing (FR-006)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    intent: Key
    location: Annotated[str, Field(min_length=1, max_length=MAX_LOCATION)] | None
    duration: Duration | None
    description: Annotated[str, Field(min_length=1)]
    urgency: Urgency  # advisory until staff approves
    source_glosses: Annotated[tuple[GlossId, ...], Field(min_length=1)]
    missing_slots: tuple[Key, ...] = ()  # required by the intent but not given


Status = Literal["DRAFT", "CITIZEN_CONFIRMED", "APPROVED", "REJECTED"]
RequestId = Annotated[str, Field(pattern=r"^req_[0-9a-f]{32}$")]
Location = Annotated[str, Field(min_length=1, max_length=MAX_LOCATION)]


class ServiceRequest(BaseModel):
    """One row of `service_requests` (DATA_MODEL §3), immutable between transitions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: RequestId
    created_at: str
    status: Status
    source_glosses: Annotated[tuple[GlossId, ...], Field(min_length=1)]
    turkish_summary: Annotated[str, Field(min_length=1)]
    intent: Key
    category: Key
    department: Annotated[str, Field(min_length=1)]
    urgency: Urgency
    location: Location | None = None
    duration: Duration | None = None
    rag_references: tuple[dict[str, object], ...] | None = None
    citizen_confirmed: bool = False
    staff_approved: bool = False
    staff_edited: bool = False


class StaffEdits(BaseModel):
    """Staff corrections at approval; anything left out keeps the AI suggestion."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    category: Key | None = None
    department: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    urgency: Urgency | None = None
    location: Location | None = None
