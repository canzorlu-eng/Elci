"""Read-only catalog views for the staff desk (Roadmap Step 3.9)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from backend.schemas.catalog import Key, Urgency


class CategoryInfo(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    category: Key
    department: str
    default_urgency: Urgency
    notes: list[str]
    mandatory_fields: list[str]


class CategoryList(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    items: list[CategoryInfo]
