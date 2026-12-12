"""Health check response contract (docs/API_SPEC.md §1)."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict


class ComponentState(StrEnum):
    READY = "ready"
    NOT_LOADED = "not_loaded"
    DISABLED = "disabled"
    ERROR = "error"


class HealthResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: Literal["ok"]
    offline_ready: bool
    components: dict[str, ComponentState]
