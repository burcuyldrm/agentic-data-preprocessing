"""
SSRF-güvenli HTTPS indirici.

Güvenlik önlemleri:
- Yalnızca HTTPS izin verilir.
- İzin verilen alan adları allowlist ile kısıtlıdır.
- DNS çözümlemesinden sonra özel/loopback IP'ler engellenir.
- Maksimum dosya boyutu: 50 MB.
- Maksimum yönlendirme: 3.
- Zaman aşımı: 60 saniye.
"""

from __future__ import annotations

import hashlib
import ipaddress
import logging
import socket
import tempfile
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

MAX_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB
MAX_REDIRECTS  = 3
TIMEOUT_SECS   = 60

ALLOWED_DOMAINS: frozenset[str] = frozenset({
    "api.openml.org",
    "www.openml.org",
    "openml.org",
    "archive.ics.uci.edu",
    "raw.githubusercontent.com",
    "storage.googleapis.com",
    "data.world",
    "www.kaggle.com",
})


class DownloadError(Exception):
    """İndirme işlemi hatası."""


def _check_url(url: str) -> None:
    """URL'yi SSRF kontrollerinden geçirir; başarısız olursa DownloadError fırlatır."""
    parsed = urlparse(url)
    if parsed.scheme != "https":
        raise DownloadError(f"Yalnızca HTTPS URL'ler destekleniyor: {url!r}")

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
        raise DownloadError(f"DNS çözümlemesi başarısız: {hostname!r}: {exc}") from exc

    for _, _, _, _, sockaddr in addrs:
        ip_str = sockaddr[0]
        try:
            ip = ipaddress.ip_address(ip_str)
        except ValueError:
            continue
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise DownloadError(
                f"Özel/loopback IP adresine bağlantı engellendi: {ip_str} ({hostname})"
            )


def download_url_to_tempfile(url: str, suffix: str = ".csv") -> tuple[str, str]:
    """
    URL'yi SSRF güvenlik kontrollerinden geçirerek geçici bir dosyaya indirir.

    Args:
        url:    İndirilecek HTTPS URL'si.
        suffix: Geçici dosya son eki (varsayılan: .csv).

    Returns:
        (tmp_path, sha256_hex) — geçici dosya yolu ve SHA-256 özeti.

    Raises:
        DownloadError: URL geçersizse, boyut aşılırsa veya HTTP hatası oluşursa.
    """
    try:
        import requests
    except ImportError as exc:
        raise DownloadError("requests paketi gerekli: pip install requests") from exc

    _check_url(url)

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    hasher = hashlib.sha256()
    total  = 0

    try:
        resp = requests.get(
            url,
            stream=True,
            timeout=TIMEOUT_SECS,
            allow_redirects=True,
            max_redirects=MAX_REDIRECTS,
        )
        resp.raise_for_status()

        for chunk in resp.iter_content(chunk_size=65536):
            if chunk:
                total += len(chunk)
                if total > MAX_SIZE_BYTES:
                    raise DownloadError(
                        f"Dosya boyutu sınırı aşıldı ({MAX_SIZE_BYTES // (1024*1024)} MB)."
                    )
                tmp.write(chunk)
                hasher.update(chunk)
    except requests.RequestException as exc:
        raise DownloadError(f"HTTP indirme hatası: {exc}") from exc
    finally:
        tmp.close()

    logger.info("İndirme tamamlandı: %d bayt, sha256=%s...", total, hasher.hexdigest()[:12])
    return tmp.name, hasher.hexdigest()
