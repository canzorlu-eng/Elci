"""Staff reply contracts (API_SPEC §5, FR-009)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.schemas.request import RequestId

MAX_REPLY_CHARS = 500
ReplyId = Annotated[str, Field(pattern=r"^rep_[0-9a-f]{32}$")]
ReplySource = Literal["speech", "text"]


class StaffReply(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    reply_id: ReplyId
    request_id: RequestId
    created_at: datetime
    source: ReplySource
    transcript: str
    sentences: list[str]
    pictograms: list[str]
    simplified_by: Literal["rules", "llm"] = "rules"


class ReplyLatency(BaseModel):
    model_config = ConfigDict(frozen=True)

    stt_ms: float | None
    simplify_ms: float  # the whole simplification, LLM included
    llm_ms: float | None = None  # None when the LLM was not asked


class ReplyResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    reply: StaffReply
    latency_ms: ReplyLatency


class TextReplyCreate(BaseModel):
    """A typed staff reply: the fallback when there is no microphone or STT (Roadmap §6)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    request_id: RequestId
    text: Annotated[str, Field(min_length=1, max_length=MAX_REPLY_CHARS)]


class ReplyList(BaseModel):
    model_config = ConfigDict(frozen=True)

    items: list[StaffReply]
