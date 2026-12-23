"""
Süreç içi istek sınırlama (NFR-04).

Kayan 60 saniyelik pencere; sayaçlar bellekte tutulur ve kilitle korunur.
Birden fazla uvicorn işçisi kullanılırsa sınır işçi başına uygulanır.

Kovalar:
  user:<id>          — Geçerli token taşıyan istekler (kullanıcı başına).
  anon:<ip>          — Tokensız veya geçersiz tokenlı istekler.
  auth-ip:<ip>       — /auth/login ve /auth/register toplamı.
  login:<e-posta>:<ip> — Başarısız giriş denemeleri (başarılı giriş iade edilir).

Laravel frontend tüm trafiği tek IP'den ilettiği için genel sınır kullanıcı
bazlıdır. X-Forwarded-For burada OKUNMAZ (istemci sahteleyebilir); güvenilir
bir ters vekil varsa uvicorn'un --forwarded-allow-ips ayarı request.client'ı
doğru biçimde günceller.
"""

import math
import os
import threading
import time
from collections import deque
from typing import Optional

from fastapi import HTTPException, status
from jwt import InvalidTokenError
from starlette.requests import Request

from src.api.errors import error_response
from src.auth import decode_access_token

WINDOW_SECONDS = 60.0
_MAX_KEYS = 10_000
_AUTH_PATHS = {"/auth/login", "/auth/register"}
_EXEMPT_PATHS = {"/system/health"}
_MESSAGE = "Çok fazla istek gönderildi. Lütfen {seconds} saniye sonra tekrar deneyin."

_DEFAULTS = {
    "RATE_LIMIT_USER_PER_MINUTE":    1200,
    "RATE_LIMIT_ANON_PER_MINUTE":    300,
    "RATE_LIMIT_AUTH_IP_PER_MINUTE": 120,
    "RATE_LIMIT_LOGIN_PER_MINUTE":   10,
}


def _enabled() -> bool:
    return os.getenv("RATE_LIMIT_ENABLED", "true").lower().strip() not in ("0", "false", "no")


def _limit(name: str) -> int:
    try:
        return max(1, int(os.getenv(name, str(_DEFAULTS[name]))))
    except ValueError:
        return _DEFAULTS[name]


class SlidingWindowLimiter:
    """Anahtar başına son `window` saniyedeki istekleri sayan thread-güvenli sayaç."""

    def __init__(self, window: float = WINDOW_SECONDS, max_keys: int = _MAX_KEYS):
        self._window = window
        self._max_keys = max_keys
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int) -> Optional[int]:
        """İsteği sayar. Sınır aşıldıysa saymaz ve beklenecek saniyeyi döndürür."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits.get(key)
            if hits is None:
                if len(self._hits) >= self._max_keys:
                    self._prune(now)
                hits = self._hits[key] = deque()
            while hits and hits[0] <= now - self._window:
                hits.popleft()
            if len(hits) >= limit:
                return max(1, math.ceil(hits[0] + self._window - now))
            hits.append(now)
            return None

    def refund(self, key: str) -> None:
        """Son sayılan isteği geri alır (başarılı giriş)."""
        with self._lock:
            hits = self._hits.get(key)
            if hits:
                hits.pop()

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

    def _prune(self, now: float) -> None:
        for key in [k for k, h in self._hits.items() if not h or h[-1] <= now - self._window]:
            del self._hits[key]
        # Hepsi güncelse en eski eklenen anahtarları at: bellek sınırsız büyümesin.
        while len(self._hits) >= self._max_keys:
            del self._hits[next(iter(self._hits))]


limiter = SlidingWindowLimiter()


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _general_bucket(request: Request) -> tuple[str, int]:
    # scope["path"] kullanılır: request.url Host başlığından kurulur, sahtelenebilir.
    if request.scope["path"].rstrip("/") in _AUTH_PATHS:
        return f"auth-ip:{_client_ip(request)}", _limit("RATE_LIMIT_AUTH_IP_PER_MINUTE")
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token:
        # Yalnızca imzası doğrulanan token kendi kovasını alır; aksi halde
        # rastgele token üretmek sınırı atlatırdı.
        try:
            user_id = decode_access_token(token.strip()).get("user_id")
            return f"user:{user_id}", _limit("RATE_LIMIT_USER_PER_MINUTE")
        except InvalidTokenError:
            pass
    return f"anon:{_client_ip(request)}", _limit("RATE_LIMIT_ANON_PER_MINUTE")


class RateLimitMiddleware:
    """Genel sınırı uygulayan ASGI ara katmanı."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] == "OPTIONS" \
                or scope["path"] in _EXEMPT_PATHS or not _enabled():
            await self.app(scope, receive, send)
            return
        key, limit = _general_bucket(Request(scope))
        retry_after = limiter.hit(key, limit)
        if retry_after is not None:
            response = error_response(
                status.HTTP_429_TOO_MANY_REQUESTS,
                _MESSAGE.format(seconds=retry_after),
                {"Retry-After": str(retry_after)},
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


def reserve_login_attempt(request: Request, email: str) -> Optional[str]:
    """
    Giriş denemesini parola doğrulanmadan ÖNCE sayar (eşzamanlı deneme yarışı
    olmasın). Dönen anahtar başarılı girişte limiter.refund'a verilir.
    """
    if not _enabled():
        return None
    key = f"login:{email.lower()}:{_client_ip(request)}"
    retry_after = limiter.hit(key, _limit("RATE_LIMIT_LOGIN_PER_MINUTE"))
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=_MESSAGE.format(seconds=retry_after),
            headers={"Retry-After": str(retry_after)},
        )
    return key
