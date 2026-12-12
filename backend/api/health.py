"""GET /api/v1/health — service readiness and offline component status."""

from fastapi import APIRouter, Request

from backend.schemas.health import HealthResponse
from backend.services.health import build_health

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def get_health(request: Request) -> HealthResponse:
    return build_health(request.app.state.components)
