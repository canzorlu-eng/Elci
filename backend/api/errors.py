"""Standard error envelope for every 4xx/5xx (API_SPEC §7).

Messages are Turkish because the kiosk shows them to citizens. Validation errors list the
failing fields but never echo the submitted values: a landmark payload can be megabytes,
and it is citizen data.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from backend.schemas.sign import ErrorResponse

logger = logging.getLogger("elci.api")
MAX_REPORTED_ERRORS = 20
HTTP_CODES = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 413: "PAYLOAD_TOO_LARGE"}


class ApiError(Exception):
    def __init__(self, status_code: int, error_code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message


def _envelope(status: int, code: str, message: str, details: dict[str, object]) -> JSONResponse:
    body = ErrorResponse(error_code=code, message=message, details=details)
    return JSONResponse(status_code=status, content=body.model_dump())


async def _api_error(_request: Request, error: Exception) -> JSONResponse:
    if not isinstance(error, ApiError):  # handlers are registered per type
        raise error
    return _envelope(error.status_code, error.error_code, error.message, {})


async def _validation_error(_request: Request, error: Exception) -> JSONResponse:
    if not isinstance(error, RequestValidationError):  # handlers are registered per type
        raise error
    fields = [
        {"loc": list(item.get("loc", ())), "msg": str(item.get("msg", ""))}
        for item in error.errors()[:MAX_REPORTED_ERRORS]
    ]
    return _envelope(422, "INVALID_REQUEST", "Gönderilen veri geçersiz.", {"errors": fields})


async def _http_error(_request: Request, error: Exception) -> JSONResponse:
    if not isinstance(error, HTTPException):  # handlers are registered per type
        raise error
    code = HTTP_CODES.get(error.status_code, f"HTTP_{error.status_code}")
    return _envelope(error.status_code, code, str(error.detail), {})


async def _unexpected_error(request: Request, error: Exception) -> JSONResponse:
    logger.exception("unhandled error on %s %s", request.method, request.url.path, exc_info=error)
    return _envelope(500, "INTERNAL_ERROR", "Beklenmeyen bir hata oluştu.", {})


def install_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error)
    app.add_exception_handler(RequestValidationError, _validation_error)
    app.add_exception_handler(HTTPException, _http_error)
    app.add_exception_handler(Exception, _unexpected_error)
