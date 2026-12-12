"""POST /api/v1/sign/recognize — one Push-to-Sign capture (FR-002, FR-004)."""

from __future__ import annotations

import logging
import sqlite3

from fastapi import APIRouter, Request

from backend.api.errors import ApiError
from backend.db.repositories import insert_telemetry
from backend.schemas.sign import RecognizeRequest, RecognizeResponse
from backend.services.sign_recognition import RecognizeResult, SignRecognizer

router = APIRouter(tags=["sign"])
logger = logging.getLogger("elci.sign")


def _recognizer(request: Request) -> SignRecognizer:
    """Checked inside the handler, so an invalid body gets 422 even before the model loads."""
    recognizer: SignRecognizer | None = request.app.state.recognizer
    if recognizer is None:
        raise ApiError(
            503, "SLR_NOT_READY", "İşaret tanıma hazır değil. Lütfen görevliye haber verin."
        )
    return recognizer


@router.post("/sign/recognize", response_model=RecognizeResponse)
def recognize(body: RecognizeRequest, request: Request) -> RecognizeResult:
    recognition = _recognizer(request).recognize(body)
    try:
        insert_telemetry(request.app.state.settings.database_path, recognition.telemetry)
    except sqlite3.Error:
        # Telemetry is for the dashboard; losing one event must not fail the citizen.
        logger.exception("telemetry insert failed")
    return recognition.response
