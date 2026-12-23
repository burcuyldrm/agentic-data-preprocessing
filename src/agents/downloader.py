"""
SSRF-güvenli HTTPS indirici.

OpenML/UCI katalog, metadata ve veri dosyası isteklerinin TAMAMI bu modülden geçer.

Güvenlik önlemleri:
- Yalnızca HTTPS (443) izin verilir; URL içinde kimlik bilgisi reddedilir.
- İzin verilen alan adları allowlist ile kısıtlıdır.
- DNS çözümlemesinden sonra özel/loopback IP'ler engellenir.
- Yönlendirmeler elle izlenir; HER hedef aynı kontrollerden yeniden geçer (en fazla 3).
- Maksimum dosya boyutu: 50 MB. Zaman aşımı: 60 saniye (bağlantı/okuma), toplam 180 saniye.
- Geçici hatalar (ağ, HTTP 429/5xx) üstel beklemeyle 3 kez yeniden denenir;
  güvenlik reddi ve diğer 4xx yanıtları yeniden denenmez.
- Hata durumunda geçici dosya silinir.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import logging
import os
import socket
import tempfile
import time
from typing import Any
from urllib.parse import urljoin, urlparse

logger = logging.getLogger(__name__)

MAX_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB
MAX_REDIRECTS  = 3
TIMEOUT_SECS   = 60
TOTAL_TIMEOUT_SECS = 180           # tek denemenin toplam süresi (yavaş akış koruması)
MAX_RETRIES    = 3                 # ilk denemeden sonraki yeniden deneme sayısı
BACKOFF_BASE_SECS    = 1.0         # 1 sn, 2 sn, 4 sn
MAX_RETRY_AFTER_SECS = 30.0

_REDIRECT_CODES = frozenset({301, 302, 303, 307, 308})

# Yalnızca fiilen kullanılan resmi kaynaklar.
ALLOWED_DOMAINS: frozenset[str] = frozenset({
    "api.openml.org",
    "www.openml.org",
    "openml.org",
    "archive.ics.uci.edu",
})


class DownloadError(Exception):
    """İndirme işlemi hatası (kalıcı; yeniden denenmez)."""


class TransientDownloadError(DownloadError):
    """Yeniden denenebilir geçici indirme hatası."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def _check_url(url: str) -> None:
    """URL'yi SSRF kontrollerinden geçirir; başarısız olursa DownloadError fırlatır."""
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise DownloadError(f"Yalnızca HTTPS URL'ler destekleniyor: {url!r}")

    try:
        port = parsed.port
    except ValueError as exc:
        raise DownloadError("URL'de geçersiz port.") from exc
    if port not in (None, 443) or parsed.username or parsed.password:
        raise DownloadError("URL'de özel port veya kimlik bilgisi kullanılamaz.")

    hostname = parsed.hostname or ""
    if not hostname:
        raise DownloadError("URL'de geçerli bir alan adı bulunamadı.")

    if hostname not in ALLOWED_DOMAINS:
        raise DownloadError(
            f"İzin verilmeyen alan adı: {hostname!r}. "
            f"İzin verilenler: {sorted(ALLOWED_DOMAINS)}"
        )

    _check_hostname_not_private(hostname)


def _check_hostname_not_private(hostname: str) -> None:
    """DNS çözümlemesinden sonra özel/loopback adresleri engeller."""
    try:
        addrs = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise TransientDownloadError(f"DNS çözümlemesi başarısız: {hostname!r}") from exc

    for _, _, _, _, sockaddr in addrs:
        ip_str = sockaddr[0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            raise DownloadError(
                f"Özel/loopback IP adresine bağlantı engellendi: {ip_str} ({hostname})"
            )


def _open_following_redirects(url: str):
    """Yönlendirmeleri elle izler; her adımda URL güvenlik kontrolünü uygular."""
    import requests

    for _ in range(MAX_REDIRECTS + 1):
        _check_url(url)
        resp = requests.get(url, stream=True, timeout=TIMEOUT_SECS, allow_redirects=False)
        if resp.status_code not in _REDIRECT_CODES:
            return resp
        location = resp.headers.get("Location")
        resp.close()
        if not location:
            raise DownloadError("HTTP yönlendirmesinde hedef adres yok.")
        url = urljoin(url, location)
    raise DownloadError(f"Yönlendirme sınırı aşıldı ({MAX_REDIRECTS}).")


def _retry_after_seconds(resp) -> float | None:
    try:
        return min(max(0.0, float(resp.headers.get("Retry-After"))), MAX_RETRY_AFTER_SECS)
    except (TypeError, ValueError):
        return None


def _download_once(url: str, suffix: str, max_bytes: int) -> tuple[str, str]:
    """Tek indirme denemesi; her türlü hatada geçici dosyayı siler."""
    import requests

    resp = None
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    hasher = hashlib.sha256()
    total  = 0
    started = time.monotonic()
    ok = False

    try:
        resp = _open_following_redirects(url)
        code = resp.status_code
        if code == 429 or code >= 500:
            raise TransientDownloadError(
                f"HTTP indirme hatası: kaynak {code} döndürdü.", _retry_after_seconds(resp)
            )
        resp.raise_for_status()

        for chunk in resp.iter_content(chunk_size=65536):
            if time.monotonic() - started > TOTAL_TIMEOUT_SECS:
                raise TransientDownloadError("HTTP indirme hatası: toplam süre sınırı aşıldı.")
            if chunk:
                total += len(chunk)
                if total > max_bytes:
                    raise DownloadError(
                        f"Dosya boyutu sınırı aşıldı ({max_bytes // (1024*1024)} MB)."
                    )
                tmp.write(chunk)
                hasher.update(chunk)
        ok = True
    except requests.HTTPError as exc:
        raise DownloadError(
            f"HTTP indirme hatası: kaynak {resp.status_code} döndürdü."
        ) from exc
    except requests.exceptions.SSLError as exc:
        raise DownloadError("HTTP indirme hatası: TLS sertifikası doğrulanamadı.") from exc
    except (requests.ConnectionError, requests.Timeout,
            requests.exceptions.ChunkedEncodingError) as exc:
        raise TransientDownloadError(
            f"HTTP indirme hatası: ağ bağlantısı kurulamadı veya kesildi ({type(exc).__name__})."
        ) from exc
    except requests.RequestException as exc:
        raise DownloadError(f"HTTP indirme hatası: {type(exc).__name__}.") from exc
    finally:
        tmp.close()
        if resp is not None:
            resp.close()
        if not ok:
            os.unlink(tmp.name)

    logger.info("İndirme tamamlandı: %d bayt, sha256=%s...", total, hasher.hexdigest()[:12])
    return tmp.name, hasher.hexdigest()


def download_url_to_tempfile(
    url: str,
    suffix: str = ".csv",
    *,
    max_bytes: int = MAX_SIZE_BYTES,
    max_retries: int = MAX_RETRIES,
) -> tuple[str, str]:
    """
    URL'yi SSRF güvenlik kontrollerinden geçirerek geçici bir dosyaya indirir.

    Args:
        url:         İndirilecek HTTPS URL'si.
        suffix:      Geçici dosya son eki (varsayılan: .csv).
        max_bytes:   Boyut sınırı (varsayılan 50 MB).
        max_retries: Geçici hatalarda yeniden deneme sayısı.

    Returns:
        (tmp_path, sha256_hex) — geçici dosya yolu ve SHA-256 özeti.
        Dosyayı silmek çağıranın sorumluluğundadır.

    Raises:
        DownloadError: URL geçersizse, boyut aşılırsa veya HTTP hatası oluşursa.
    """
    for attempt in range(max_retries + 1):
        try:
            return _download_once(url, suffix, max_bytes)
        except TransientDownloadError as exc:
            if attempt == max_retries:
                raise
            delay = exc.retry_after if exc.retry_after is not None else BACKOFF_BASE_SECS * 2 ** attempt
            logger.warning("Geçici indirme hatası (deneme %d/%d), %.1f sn sonra yinelenecek: %s",
                           attempt + 1, max_retries + 1, delay, exc)
            time.sleep(delay)
    raise AssertionError("ulaşılamaz")  # pragma: no cover


def fetch_text(url: str, *, max_bytes: int, max_retries: int = MAX_RETRIES) -> str:
    """Güvenli indiriciyle metin/HTML yanıtı alır."""
    path, _ = download_url_to_tempfile(url, suffix=".txt", max_bytes=max_bytes, max_retries=max_retries)
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read()
    finally:
        os.unlink(path)


def fetch_json(url: str, *, max_retries: int = MAX_RETRIES) -> Any:
    """Güvenli indiriciyle JSON yanıtı alır; geçersiz JSON → DownloadError."""
    path, _ = download_url_to_tempfile(url, suffix=".json", max_retries=max_retries)
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except ValueError as exc:
        raise DownloadError("Kaynak geçerli bir JSON yanıtı döndürmedi.") from exc
    finally:
        os.unlink(path)
