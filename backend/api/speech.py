"""Staff → citizen replies: speech or typed text → simple Turkish + pictograms (FR-009).

A reply belongs to one request (D21): staff answer the request they are looking at, and the
kiosk that sent it polls `GET /speech/replies?request_id=`. Replies live in memory only.
With the local LLM loaded (Step 4.5), the wording may be its guarded rewrite.
"""

from __future__ import annotations

import time
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Form, Query, Request, UploadFile

from backend.api.errors import ApiError
from backend.config import Settings
from backend.db.request_repository import get_request
from backend.schemas.speech import (
    ReplyLatency,
    ReplyList,
    ReplyResponse,
    ReplySource,
    StaffReply,
    TextReplyCreate,
)
from backend.services.llm_ollama import StructuredLlm
from backend.services.reply_store import ReplyStore
from backend.services.simplify import PictogramRule, rewrite_reply
from backend.services.stt_whisper import AudioError, Transcriber, decode

router = APIRouter(prefix="/speech", tags=["speech"])
REQUEST_ID = r"^req_[0-9a-f]{32}$"
# wav, or what MediaRecorder produces: webm/opus (Chromium, Firefox) or ogg/opus (D13).
AUDIO_TYPES = frozenset(
    {"audio/wav", "audio/x-wav", "audio/wave", "audio/vnd.wave", "audio/webm", "audio/ogg"}
)
OPEN_STATUSES = frozenset({"CITIZEN_CONFIRMED", "APPROVED"})
STT_UNAVAILABLE = "Ses tanıma kullanılamıyor. Lütfen yazarak yanıt verin."


def _settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def _store(request: Request) -> ReplyStore:
    store: ReplyStore = request.app.state.replies
    return store


def _check_target(request: Request, request_id: str) -> None:
    """Staff can answer a request the citizen confirmed; never a draft or a rejected one."""
    found = get_request(_settings(request).database_path, request_id)
    if found is None:
        raise ApiError(404, "REQUEST_NOT_FOUND", "Talep bulunamadı.")
    if found.status not in OPEN_STATUSES:
        raise ApiError(409, "REQUEST_NOT_OPEN", "Bu talebe yanıt verilemez.")


def _read_audio(request: Request, audio: UploadFile) -> bytes:
    media_type = (audio.content_type or "").split(";")[0].strip().lower()
    if media_type not in AUDIO_TYPES:
        raise ApiError(415, "UNSUPPORTED_AUDIO", "Ses biçimi desteklenmiyor (wav, webm veya ogg).")
    limit = _settings(request).speech_max_bytes
    data = audio.file.read(limit + 1)
    if len(data) > limit:
        raise ApiError(413, "AUDIO_TOO_LARGE", "Ses kaydı çok büyük.")
    return data


def _reply(
    request: Request, request_id: str, text: str, source: ReplySource, stt_ms: float | None
) -> ReplyResponse:
    rules: tuple[PictogramRule, ...] = request.app.state.reply_rules
    llm: StructuredLlm | None = request.app.state.llm
    started = time.perf_counter()
    rewrite = rewrite_reply(text, rules, llm)
    simplify_ms = (time.perf_counter() - started) * 1000
    simple = rewrite.simplified
    if not simple.sentences:
        raise ApiError(422, "NO_SPEECH", "Konuşma algılanamadı. Lütfen tekrar deneyin.")
    reply = StaffReply(
        reply_id=f"rep_{uuid.uuid4().hex}",
        request_id=request_id,
        created_at=datetime.now(UTC),
        source=source,
        transcript=text,
        sentences=list(simple.sentences),
        pictograms=list(simple.pictograms),
        simplified_by="llm" if rewrite.used_llm else "rules",
    )
    _store(request).add(reply)
    latency = ReplyLatency(stt_ms=stt_ms, simplify_ms=simplify_ms, llm_ms=rewrite.llm_ms)
    return ReplyResponse(reply=reply, latency_ms=latency)


@router.post("/transcribe", status_code=201, response_model=ReplyResponse)
def transcribe(
    request: Request,
    request_id: Annotated[str, Form(pattern=REQUEST_ID)],
    audio: UploadFile,
) -> ReplyResponse:
    _check_target(request, request_id)
    transcriber: Transcriber | None = request.app.state.transcriber
    if transcriber is None:
        raise ApiError(503, "STT_UNAVAILABLE", STT_UNAVAILABLE)
    data = _read_audio(request, audio)
    started = time.perf_counter()
    try:
        decoded = decode(data, max_seconds=_settings(request).speech_max_seconds)
    except AudioError as error:
        raise ApiError(422, error.code, error.message_tr) from error
    text = transcriber.transcribe(decoded.samples)
    stt_ms = (time.perf_counter() - started) * 1000
    return _reply(request, request_id, text, "speech", stt_ms)


@router.post("/replies", status_code=201, response_model=ReplyResponse)
def typed_reply(body: TextReplyCreate, request: Request) -> ReplyResponse:
    _check_target(request, body.request_id)
    return _reply(request, body.request_id, body.text, "text", None)


@router.get("/replies", response_model=ReplyList)
def replies(request: Request, request_id: Annotated[str, Query(pattern=REQUEST_ID)]) -> ReplyList:
    return ReplyList(items=list(_store(request).replies(request_id)))
