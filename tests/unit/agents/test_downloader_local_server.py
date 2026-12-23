"""
İndiricinin gerçek `requests` çağrılarıyla yerel HTTP sunucusuna karşı testleri.

Regresyon: `requests.get(max_redirects=...)` geçersiz bir parametreydi ve her gerçek
indirme TypeError veriyordu; requests mock'landığı için testler bunu yakalamıyordu.
Burada requests MOCK'LANMAZ. Yalnızca URL kontrolü, tek bir yerel adres (test
sunucusu) için esnetilir; diğer tüm adresler üretimdeki kontrolden geçer.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

import src.agents.downloader as downloader
from src.agents.downloader import (
    ALLOWED_DOMAINS, DownloadError, TransientDownloadError, download_url_to_tempfile, fetch_json,
)

_CSV = b"a,b\n1,2\n3,4\n"


@pytest.fixture
def server(tmp_path, monkeypatch):
    """`routes[path] = [(kod, başlıklar, gövde), ...]`; son yanıt tekrarlanır."""
    routes: dict[str, list] = {}
    hits: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            responses = routes[self.path]
            code, headers, body = responses.pop(0) if len(responses) > 1 else responses[0]
            self.send_response(code)
            for k, v in {"Content-Length": str(len(body)), **headers}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_port}"

    real_check = downloader._check_url
    monkeypatch.setattr(downloader, "_check_url",
                        lambda url: None if url.startswith(base + "/") else real_check(url))
    sleeps: list[float] = []
    monkeypatch.setattr(downloader.time, "sleep", sleeps.append)
    tmp_dir = tmp_path / "tmp"
    tmp_dir.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_dir))

    class S:
        pass
    s = S()
    s.base, s.routes, s.hits, s.sleeps, s.tmp_dir = base, routes, hits, sleeps, tmp_dir
    yield s
    httpd.shutdown()
    httpd.server_close()


def test_real_request_downloads_file(server):
    server.routes["/d.csv"] = [(200, {}, _CSV)]
    path, digest = download_url_to_tempfile(server.base + "/d.csv")
    with open(path, "rb") as fh:
        assert fh.read() == _CSV
    assert digest == hashlib.sha256(_CSV).hexdigest()


def test_allowed_redirect_is_followed(server):
    server.routes["/r"] = [(302, {"Location": "/d.csv"}, b"")]
    server.routes["/d.csv"] = [(200, {}, _CSV)]
    path, _ = download_url_to_tempfile(server.base + "/r")
    assert os.path.getsize(path) == len(_CSV)


@pytest.mark.parametrize("target, message", [
    ("https://169.254.169.254/latest/meta-data", "İzin verilmeyen"),
    ("https://evil.example.com/x.csv", "İzin verilmeyen"),
    ("http://www.openml.org/x.csv", "HTTPS"),
    ("https://www.openml.org:8443/x.csv", "port"),
])
def test_redirect_to_forbidden_target_is_blocked_without_retry(server, target, message):
    server.routes["/r"] = [(302, {"Location": target}, b"")]
    with pytest.raises(DownloadError, match=message):
        download_url_to_tempfile(server.base + "/r")
    assert server.hits == ["/r"] and server.sleeps == []
    assert os.listdir(server.tmp_dir) == []


def test_redirect_to_allowlisted_host_resolving_to_private_ip_is_blocked(server, monkeypatch):
    server.routes["/r"] = [(302, {"Location": "https://www.openml.org/x"}, b"")]
    real = downloader.socket.getaddrinfo
    monkeypatch.setattr(downloader.socket, "getaddrinfo", lambda host, *a, **k: (
        [(None, None, None, None, ("::ffff:10.0.0.5", 0))] if host == "www.openml.org" else real(host, *a, **k)
    ))
    with pytest.raises(DownloadError, match="Özel/loopback"):
        download_url_to_tempfile(server.base + "/r")


def test_redirect_loop_is_limited(server):
    server.routes["/loop"] = [(302, {"Location": "/loop"}, b"")]
    with pytest.raises(DownloadError, match="Yönlendirme sınırı"):
        download_url_to_tempfile(server.base + "/loop")
    assert len(server.hits) == downloader.MAX_REDIRECTS + 1


@pytest.mark.parametrize("code", [429, 500, 503])
def test_transient_status_retried_with_exponential_backoff(server, code):
    server.routes["/d.csv"] = [(code, {}, b"")] * 3 + [(200, {}, _CSV)]
    path, _ = download_url_to_tempfile(server.base + "/d.csv")
    assert os.path.getsize(path) == len(_CSV)
    assert len(server.hits) == 4 and server.sleeps == [1.0, 2.0, 4.0]


def test_retry_after_header_is_respected_and_capped(server):
    server.routes["/d.csv"] = [(429, {"Retry-After": "7"}, b""), (429, {"Retry-After": "9999"}, b""),
                               (200, {}, _CSV)]
    download_url_to_tempfile(server.base + "/d.csv")
    assert server.sleeps == [7.0, downloader.MAX_RETRY_AFTER_SECS]


def test_gives_up_after_three_retries_and_removes_temp_files(server):
    server.routes["/d.csv"] = [(503, {}, b"")]
    with pytest.raises(TransientDownloadError, match="503"):
        download_url_to_tempfile(server.base + "/d.csv")
    assert len(server.hits) == 1 + downloader.MAX_RETRIES
    assert os.listdir(server.tmp_dir) == []


@pytest.mark.parametrize("code", [400, 403, 404])
def test_client_errors_not_retried(server, code):
    server.routes["/d.csv"] = [(code, {}, b"")]
    with pytest.raises(DownloadError, match=str(code)):
        download_url_to_tempfile(server.base + "/d.csv")
    assert len(server.hits) == 1
    assert os.listdir(server.tmp_dir) == []


def test_truncated_body_is_retried_then_succeeds(server):
    server.routes["/d.csv"] = [(200, {"Content-Length": "999", "Connection": "close"}, _CSV), (200, {}, _CSV)]
    path, _ = download_url_to_tempfile(server.base + "/d.csv")
    assert os.path.getsize(path) == len(_CSV)
    assert len(server.hits) == 2


def test_connection_refused_is_retried(server):
    server.routes["/r"] = [(302, {"Location": "/d.csv"}, b"")]

    def _refused(*args, **kwargs):
        calls.append(1)
        return real_get(server.base.rsplit(":", 1)[0] + ":1/", **kwargs)

    import requests
    calls: list = []
    real_get = requests.get
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(requests, "get", _refused)
        with pytest.raises(TransientDownloadError, match="ağ bağlantısı"):
            download_url_to_tempfile(server.base + "/r")
    assert len(calls) == 1 + downloader.MAX_RETRIES


def test_size_limit_removes_temp_file(server):
    server.routes["/big"] = [(200, {}, b"x" * 200_000)]
    with pytest.raises(DownloadError, match="boyutu"):
        download_url_to_tempfile(server.base + "/big", max_bytes=100_000)
    assert len(server.hits) == 1
    assert os.listdir(server.tmp_dir) == []


def test_fetch_json(server):
    server.routes["/ok"] = [(200, {}, b'{"x": 1}')]
    server.routes["/bad"] = [(200, {}, b"<html>")]
    assert fetch_json(server.base + "/ok") == {"x": 1}
    with pytest.raises(DownloadError, match="JSON"):
        fetch_json(server.base + "/bad")
    assert os.listdir(server.tmp_dir) == []


def test_allowlist_contains_only_used_sources():
    assert ALLOWED_DOMAINS == {"api.openml.org", "www.openml.org", "openml.org", "archive.ics.uci.edu"}


def test_url_with_credentials_rejected():
    with pytest.raises(DownloadError, match="kimlik"):
        downloader._check_url("https://user:pass@www.openml.org/x")
