"""
UCI ML Repository veri seti keşfi ve indirme sağlayıcısı.

Keşif, metadata ve CSV indirme UCI'ın resmi API'sinden güvenli indirici
(HTTPS + allowlist + boyut sınırı + yeniden deneme) ile yapılır:
  Arama:    https://archive.ics.uci.edu/api/datasets/list?filter=python&search=<kw>
  Metadata: https://archive.ics.uci.edu/api/dataset?id=<id>  (data_url alanı CSV'yi gösterir)
  Lisans:   https://archive.ics.uci.edu/dataset/<id>  (API lisans vermez; sayfanın License bölümü okunur)

`ucimlrepo` paketi kullanılmaz: kendi HTTP katmanı bu güvenceleri uygulamaz.
Ağ hatası durumunda arama boş liste, indirme DownloadError ile sonuçlanır.
"""

from __future__ import annotations

import html
import logging
import os
import re
import urllib.parse
from typing import Optional

import pandas as pd

from src.agents.downloader import DownloadError, download_url_to_tempfile, fetch_json, fetch_text
from src.agents.schemas import DatasetCandidate, ResearchIntent
from src.agents.validator import store_dataframe, validate_csv

logger = logging.getLogger(__name__)

_UCI_API_LIST_URL    = "https://archive.ics.uci.edu/api/datasets/list"
_UCI_API_DATASET_URL = "https://archive.ics.uci.edu/api/dataset"
_UCI_PAGE_URL        = "https://archive.ics.uci.edu/dataset"
_MAX_PAGE_BYTES      = 3 * 1024 * 1024

_LICENSE_SECTION  = re.compile(r">\s*License\s*</h\d>(.*?)</div>", re.DOTALL | re.IGNORECASE)
_LICENSE_SENTENCE = re.compile(r"\blicensed under an? (.{2,200}?) license\b", re.IGNORECASE)


def _task_from_text(text: str) -> Optional[str]:
    """Metin tek bir desteklenen görev türü bildiriyorsa onu döndürür."""
    text = text.lower()
    if "classification" in text:
        return "classification"
    if "regression" in text:
        return "regression"
    return None


def search_uci(
    intent: ResearchIntent,
    max_results: int = 20,
    errors: Optional[list[str]] = None,
) -> list[DatasetCandidate]:
    """
    UCI ML Repo'da intent'e göre veri seti arar.

    Arama stratejisi:
    1. topic_keywords (veya keywords) içindeki ilk 3 kelime ile ayrı ayrı API araması yap.
    2. Sonuçları kaynak ID'sine göre tekilleştir.
    3. description alanından görev türünü çıkar, task_type ile filtrele.
    4. En fazla max_results aday döndür.

    Başarısız aramalar `errors` listesine eklenir; diğer sonuçlar korunur.
    """
    topic_kws = intent.topic_keywords or intent.keywords
    seen_ids: set[str] = set()
    raw_items: list[dict] = []
    failed = 0

    for kw in topic_kws[:3]:
        url = _UCI_API_LIST_URL + "?" + urllib.parse.urlencode(
            {"filter": "python", "search": kw.lower()}
        )
        try:
            resp_json = fetch_json(url)
            if resp_json.get("status") != 200:
                raise DownloadError(f"UCI API hata yanıtı: {resp_json.get('message', '')}")
            items = resp_json.get("data") or []
        except Exception as exc:
            logger.warning("UCI API isteği başarısız (kw=%r): %s", kw, exc)
            failed += 1
            continue

        for item in items:
            sid = str(item.get("id", "")).strip()
            if not sid.isdigit() or sid in seen_ids:
                continue
            seen_ids.add(sid)
            raw_items.append(item)

    if failed and errors is not None:
        errors.append("uci: kataloğa erişilemedi" if failed == len(topic_kws[:3])
                      else "uci: bazı aramalar başarısız oldu; sonuçlar eksik olabilir")

    if not raw_items:
        logger.info("UCI: hiçbir aday bulunamadı (anahtar kelimeler: %s)", topic_kws)
        return []

    candidates: list[DatasetCandidate] = []
    for item in raw_items:
        desc = str(item.get("description", "") or "")
        candidates.append(DatasetCandidate(
            name=str(item.get("name", f"uci_{item.get('id', '?')}")),
            source="uci",
            source_id=str(int(item["id"])),
            description=desc or None,
            reported_task_type=_task_from_text(desc),
        ))

    # Görev türüne göre filtrele — eşleşen yoksa tüm adayları döndür.
    task_matched = [c for c in candidates if c.reported_task_type == intent.task_type]
    if len(task_matched) >= 3:
        candidates = task_matched

    logger.info("UCI: %d aday bulundu (anahtar kelimeler: %s)", len(candidates[:max_results]), topic_kws)
    return candidates[:max_results]


def _fetch_metadata(source_id: str, max_retries: int = 3) -> dict:
    url = _UCI_API_DATASET_URL + "?" + urllib.parse.urlencode({"id": int(source_id)})
    resp = fetch_json(url, max_retries=max_retries)
    data = resp.get("data") if isinstance(resp, dict) and resp.get("status") == 200 else None
    if not isinstance(data, dict):
        raise DownloadError("UCI bu veri seti için metadata döndürmedi.")
    return data


def _positive_int(value) -> Optional[int]:
    return value if isinstance(value, int) and value > 0 else None


def _license_from_page(page: str) -> Optional[str]:
    """
    Veri seti sayfasının License bölümünde açıkça adı verilen lisans.

    Bölüm yoksa veya lisans adı vermiyorsa (ör. "See linked dataset for
    licensing information.") None döner; varsayılan lisans varsayılmaz.
    """
    section = _LICENSE_SECTION.search(page)
    if not section:
        return None
    text = " ".join(html.unescape(re.sub(r"<[^>]*>", " ", section[1])).split())
    sentence = _LICENSE_SENTENCE.search(text)
    return sentence[1].strip() if sentence else None


def _fetch_license(source_id: str) -> tuple[Optional[str], Optional[str]]:
    """(lisans, okunduğu adres); sayfa alınamazsa lisans bilinmiyor kalır."""
    url = f"{_UCI_PAGE_URL}/{int(source_id)}"
    try:
        licence = _license_from_page(fetch_text(url, max_bytes=_MAX_PAGE_BYTES, max_retries=1))
    except DownloadError as exc:
        logger.warning("UCI lisans bilgisi alınamadı (%s): %s", source_id, exc)
        return None, None
    return licence, url


def enrich_uci_candidate(candidate: DatasetCandidate) -> DatasetCandidate:
    """
    Boyut, hedef ve görev türünü UCI metadata'sından, lisansı veri seti sayfasından doldurur.
    """
    meta = _fetch_metadata(candidate.source_id, max_retries=1)
    tasks = {t for t in (_task_from_text(str(t)) for t in meta.get("tasks") or []) if t}
    licence, license_source = _fetch_license(candidate.source_id)
    return candidate.model_copy(update={
        "row_count": _positive_int(meta.get("num_instances")),
        "feature_count": _positive_int(meta.get("num_features")),
        "default_target": ", ".join(str(t) for t in meta.get("target_col") or []) or None,
        "description": candidate.description or (str(meta.get("abstract") or "").strip() or None),
        # Birden fazla görev türü bildirilmişse tek tür iddia edilmez.
        "reported_task_type": tasks.pop() if len(tasks) == 1 else None,
        "license": licence,
        "license_source": license_source,
        "metadata_status": "fetched",
    })


def download_uci_dataset(candidate: DatasetCandidate, storage_dir: str) -> tuple[str, str, Optional[str]]:
    """
    UCI ML Repo veri setini güvenli indiriciyle alır ve CSV olarak saklar.

    Metadata'da rolü Feature/Target olmayan sütunlar (kimlik vb.) çıkarılır.

    Returns:
        (file_path, sha256_hex, suggested_target_column)

    Raises:
        DownloadError / ValidationError: İndirme veya CSV doğrulaması başarısız olursa.
    """
    logger.info("UCI dataset_id=%s indiriliyor...", candidate.source_id)
    meta = _fetch_metadata(candidate.source_id)
    data_url = meta.get("data_url")
    if not data_url:
        raise DownloadError("Bu UCI veri seti doğrudan CSV olarak sunulmuyor.")

    tmp_path, _ = download_url_to_tempfile(str(data_url), suffix=".csv")
    try:
        df = validate_csv(tmp_path)
    finally:
        os.unlink(tmp_path)

    roles = {str(v.get("name")): v.get("role") for v in meta.get("variables") or []}
    df = df.drop(columns=[c for c in df.columns if roles.get(c, "Feature") not in ("Feature", "Target")])
    targets = [t for t in meta.get("target_col") or [] if t in df.columns]
    target_col = targets[0] if len(targets) == 1 else None

    file_path, sha256 = store_dataframe(df, storage_dir, "uci", candidate.source_id, candidate.name)
    logger.info("UCI dataset kaydedildi: %s (%d satır)", file_path, len(df))
    return file_path, sha256, target_col
