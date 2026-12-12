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
