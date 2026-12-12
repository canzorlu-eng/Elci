"""Institutional dashboard API (Roadmap Step 5.2, FR-010, API_SPEC §6)."""

from __future__ import annotations

import logging
import sqlite3

from fastapi import APIRouter, Request

from backend.api.errors import ApiError
from backend.schemas.metrics import DashboardResponse
from backend.services.dashboard import build_dashboard

router = APIRouter(prefix="/metrics", tags=["metrics"])
logger = logging.getLogger("elci.metrics")


@router.get("/dashboard", response_model=DashboardResponse)
def dashboard(request: Request) -> DashboardResponse:
    try:
        return build_dashboard(request.app.state.settings.database_path)
    except sqlite3.Error as error:
        logger.exception("dashboard query failed")
        raise ApiError(503, "METRICS_UNAVAILABLE", "Panel verileri şu an okunamıyor.") from error
