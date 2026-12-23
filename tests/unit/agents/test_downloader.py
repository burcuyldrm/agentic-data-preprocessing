"""SSRF-güvenli indirici birim testleri."""

import ipaddress
import pytest
from unittest.mock import MagicMock, patch

from src.agents.downloader import (
    ALLOWED_DOMAINS,
    DownloadError,
    _check_hostname_not_private,
    _check_url,
    download_url_to_tempfile,
)


class TestCheckUrl:
    def test_http_rejected(self):
        with pytest.raises(DownloadError, match="HTTPS"):
            _check_url("http://api.openml.org/data/v1/download/1234")

    def test_unknown_domain_rejected(self):
        with pytest.raises(DownloadError, match="İzin verilmeyen"):
            _check_url("https://evil.example.com/file.csv")

    def test_allowed_openml_domain(self):
        # DNS çözümlemesi gerçek IP döndüreceğinden mock gerekli
        with patch("src.agents.downloader._check_hostname_not_private"):
            _check_url("https://api.openml.org/data/v1/download/1234")

    def test_allowed_uci_domain(self):
        with patch("src.agents.downloader._check_hostname_not_private"):
            _check_url("https://archive.ics.uci.edu/ml/machine-learning-databases/heart-disease/processed.cleveland.data")

    def test_missing_hostname_rejected(self):
        with pytest.raises(DownloadError):
            _check_url("https:///path/to/file.csv")


class TestCheckHostnameNotPrivate:
    def test_loopback_blocked(self):
        with patch("socket.getaddrinfo") as mock_dns:
            mock_dns.return_value = [(None, None, None, None, ("127.0.0.1", 0))]
            with pytest.raises(DownloadError, match="Özel/loopback"):
                _check_hostname_not_private("localhost")

    def test_private_ipv4_blocked(self):
        with patch("socket.getaddrinfo") as mock_dns:
            mock_dns.return_value = [(None, None, None, None, ("192.168.1.1", 0))]
            with pytest.raises(DownloadError, match="Özel/loopback"):
                _check_hostname_not_private("internal.corp")

    def test_public_ip_allowed(self):
        with patch("socket.getaddrinfo") as mock_dns:
            mock_dns.return_value = [(None, None, None, None, ("1.2.3.4", 0))]
            _check_hostname_not_private("api.openml.org")  # Hata fırlatmamalı


class TestDownloadUrlToTempfile:
    def test_non_https_raises(self):
        with pytest.raises(DownloadError, match="HTTPS"):
            download_url_to_tempfile("http://api.openml.org/data/1234")

    def test_http_error_raises(self):
        import requests

        with patch("src.agents.downloader._check_url"):
            mock_resp = MagicMock()
            mock_resp.status_code = 404
            mock_resp.raise_for_status.side_effect = requests.HTTPError("404")
            mock_resp.iter_content.return_value = iter([])
            with patch("requests.get", return_value=mock_resp):
                with pytest.raises(DownloadError, match="HTTP"):
                    download_url_to_tempfile("https://api.openml.org/data/1234")

    def test_size_limit_exceeded(self):
        big_chunk = b"x" * (51 * 1024 * 1024)

        with patch("src.agents.downloader._check_url"):
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.raise_for_status.return_value = None
            mock_resp.iter_content.return_value = iter([big_chunk])
            with patch("requests.get", return_value=mock_resp):
                with pytest.raises(DownloadError, match="boyutu"):
                    download_url_to_tempfile("https://api.openml.org/data/1234")

    def test_successful_download(self, tmp_path):
        csv_content = b"col1,col2\n1,2\n3,4\n"

        with patch("src.agents.downloader._check_url"):
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.raise_for_status.return_value = None
            mock_resp.iter_content.return_value = iter([csv_content])
            with patch("requests.get", return_value=mock_resp):
                path, sha256 = download_url_to_tempfile("https://api.openml.org/data/test")

        import os
        assert os.path.exists(path)
        assert len(sha256) == 64
        os.unlink(path)
