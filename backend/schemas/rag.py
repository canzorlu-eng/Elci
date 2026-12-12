"""One retrieved SOP, as shown to staff beside a draft request (API_SPEC §3)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from backend.schemas.catalog import Key


class RagHit(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    parent_id: str
    title: str
    department: str
    category: Key
    sla: str
    text: str
    score: float  # reranker score, or the RRF score when reranking is off
