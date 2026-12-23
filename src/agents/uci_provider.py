"""
UCI ML Repository veri seti keşfi ve indirme sağlayıcısı.

Keşif: UCI API'sine doğrudan HTTP GET istekleri gönderilir.
  list_available_datasets() kullanılmaz — bu fonksiyon veri döndürmez, yalnızca yazdırır.
  API endpoint: https://archive.ics.uci.edu/api/datasets/list?filter=python&search=<kw>

İndirme: ucimlrepo.fetch_ucirepo(id=N) kullanılır (fetch_dataset değil).
Ağ hatası veya rate-limit durumunda boş liste / RuntimeError döner.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import ssl
import urllib.parse
import urllib.request
from typing import Optional

import pandas as pd

from src.agents.schemas import DatasetCandidate, ResearchIntent

logger = logging.getLogger(__name__)

_UCI_API_LIST_URL = "https://archive.ics.uci.edu/api/datasets/list"
_REQUEST_TIMEOUT  = 15


def search_uci(intent: ResearchIntent, max_results: int = 20) -> list[DatasetCandidate]:
    """
    UCI ML Repo'da intent'e göre veri seti arar.

    Arama stratejisi:
    1. topic_keywords (veya keywords) içindeki ilk 3 kelime ile ayrı ayrı API araması yap.
    2. Sonuçları kaynak ID'sine göre tekilleştir.
    3. description alanından görev türünü çıkar, task_type ile filtrele.
    4. En fazla max_results aday döndür.

    Not: list_available_datasets() fonksiyonu veri döndürmediğinden kullanılmaz.
    """
    try:
        import certifi
        ssl_ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ssl_ctx = ssl.create_default_context()

    topic_kws = intent.topic_keywords or intent.keywords
    seen_ids: set[str] = set()
    raw_items: list[dict] = []

    for kw in topic_kws[:3]:
        url = _UCI_API_LIST_URL + "?" + urllib.parse.urlencode(
            {"filter": "python", "search": kw.lower()}
        )
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(req, context=ssl_ctx, timeout=_REQUEST_TIMEOUT) as resp:
                resp_json = json.load(resp)
        except Exception as exc:
            logger.warning("UCI API isteği başarısız (kw=%r): %s", kw, exc)
            continue

        if resp_json.get("status") != 200:
            logger.warning("UCI API hata yanıtı: %s", resp_json.get("message", ""))
            continue

        for item in resp_json.get("data", []):
            sid = str(item.get("id", "")).strip()
            if not sid or sid in seen_ids:
                continue
            seen_ids.add(sid)
            raw_items.append(item)

    if not raw_items:
        logger.info("UCI: hiçbir aday bulunamadı (anahtar kelimeler: %s)", topic_kws)
        return []

    candidates: list[DatasetCandidate] = []
    for item in raw_items:
        desc = str(item.get("description", "") or "")
        desc_lower = desc.lower()

        reported_task: Optional[str] = None
        if "classification" in desc_lower:
            reported_task = "classification"
        elif "regression" in desc_lower:
            reported_task = "regression"

        candidates.append(DatasetCandidate(
            name=str(item.get("name", f"uci_{item.get('id', '?')}")),
            source="uci",
            source_id=str(int(item["id"])),
            description=desc or None,
            reported_task_type=reported_task,
        ))

    # Görev türüne göre filtrele — eşleşen yoksa tüm adayları döndür.
    task_matched = [c for c in candidates if c.reported_task_type == intent.task_type]
    if len(task_matched) >= 3:
        candidates = task_matched

    logger.info("UCI: %d aday bulundu (anahtar kelimeler: %s)", len(candidates[:max_results]), topic_kws)
    return candidates[:max_results]


def download_uci_dataset(candidate: DatasetCandidate, storage_dir: str) -> tuple[str, str, Optional[str]]:
    """
    UCI ML Repo veri setini CSV olarak indirir.

    fetch_ucirepo(id=N) kullanılır — fetch_dataset ucimlrepo'da mevcut değildir.

    Returns:
        (file_path, sha256_hex, suggested_target_column)

    Raises:
        RuntimeError: İndirme başarısız olursa.
    """
    try:
        from ucimlrepo import fetch_ucirepo
    except ImportError as exc:
        raise RuntimeError("ucimlrepo paketi gerekli: pip install ucimlrepo") from exc

    try:
        logger.info("UCI dataset_id=%s indiriliyor...", candidate.source_id)
        dataset = fetch_ucirepo(id=int(candidate.source_id))
    except Exception as exc:
        raise RuntimeError(f"UCI indirme hatası (id={candidate.source_id}): {exc}") from exc

    try:
        X = dataset.data.features
        y = dataset.data.targets
        if y is not None and not y.empty:
            target_col = y.columns[0] if len(y.columns) == 1 else None
            df = pd.concat([X, y], axis=1)
        else:
            target_col = None
            df = X.copy()
    except Exception as exc:
        raise RuntimeError(f"UCI DataFrame birleştirme hatası: {exc}") from exc

    os.makedirs(storage_dir, exist_ok=True)
    safe_name = "".join(c if c.isalnum() or c in "-_." else "_" for c in candidate.name)
    file_path  = os.path.join(storage_dir, f"uci_{candidate.source_id}_{safe_name}.csv")
    df.to_csv(file_path, index=False)

    with open(file_path, "rb") as f:
        sha256 = hashlib.sha256(f.read()).hexdigest()

    logger.info("UCI dataset kaydedildi: %s (%d satır)", file_path, len(df))
    return file_path, sha256, target_col
