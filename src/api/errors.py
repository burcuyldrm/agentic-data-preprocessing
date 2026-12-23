"""
Standart API hata biçimi (NFR-01).

Tüm hata yanıtları aynı gövdeyi taşır:
  {"status_code": <HTTP kodu>, "message": <okunabilir metin>, "detail": <ayrıntı>}

`detail` mevcut istemciler (Laravel frontend) için korunur: HTTPException'da
metin, doğrulama hatalarında alan bazlı listedir.
"""

import logging
from http import HTTPStatus
from typing import Any, Optional

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

INTERNAL_ERROR_MESSAGE = "Beklenmeyen bir sunucu hatası oluştu. Lütfen daha sonra tekrar deneyin."


def _message(status_code: int, detail: Any) -> str:
    if isinstance(detail, str) and detail:
        return detail
    if isinstance(detail, list):
        parts = [str(d.get("msg", "")) if isinstance(d, dict) else str(d) for d in detail]
        text = "; ".join(p for p in parts if p)
        if text:
            return text
    try:
        return HTTPStatus(status_code).phrase
    except ValueError:
        return "Hata"


def error_response(status_code: int, detail: Any, headers: Optional[dict] = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=jsonable_encoder({
            "status_code": status_code,
            "message": _message(status_code, detail),
            "detail": detail,
        }),
        headers=headers,
    )


async def _http_exception_handler(request: Request, exc: StarletteHTTPException):
    return error_response(exc.status_code, exc.detail, exc.headers)


async def _validation_exception_handler(request: Request, exc: RequestValidationError):
    # 'input' ve 'ctx' çıkarılır: hatalı istekteki parola yanıta yansımamalıdır.
    detail = [{k: e[k] for k in ("type", "loc", "msg") if k in e} for e in exc.errors()]
    return error_response(422, detail)


async def _unhandled_exception_handler(request: Request, exc: Exception):
    logger.error("Yakalanmayan hata: %s %s", request.method, request.url.path, exc_info=exc)
    return error_response(500, INTERNAL_ERROR_MESSAGE)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(RequestValidationError, _validation_exception_handler)
    app.add_exception_handler(Exception, _unhandled_exception_handler)
