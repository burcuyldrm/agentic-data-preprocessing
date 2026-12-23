"""
OpenML veri seti keşfi ve indirme sağlayıcısı.

Katalog, metadata ve ARFF dosyaları OpenML'in resmi REST API'sinden güvenli
indirici (HTTPS + allowlist + boyut sınırı + yeniden deneme) ile alınır.
`openml` paketi kullanılmaz: kendi HTTP katmanı bu güvenceleri uygulamaz.

Ağ hatası durumunda boş liste döner; araştırma ajanı UCI sonuçlarıyla devam eder.
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading
import time
from typing import Optional

import pandas as pd

from src.agents.downloader import DownloadError, download_url_to_tempfile, fetch_json
from src.agents.ranker import rank_candidates
from src.agents.schemas import DatasetCandidate, ResearchIntent
from src.agents.validator import MAX_ROWS, store_dataframe

logger = logging.getLogger(__name__)

# OpenML sonuç listesi boyutu sınırı (rate-limit ve gecikme dengesi)
_MAX_SEARCH_RESULTS = 30

_API_BASE  = "https://www.openml.org/api/v1/json"
_LIST_URL  = f"{_API_BASE}/data/list/status/active/limit/10000"
_CATALOG_TTL_SECS = 3600

_catalog_lock = threading.Lock()
_catalog_cache: tuple[float, list[dict]] = (0.0, [])

_UNSPECIFIED_LICENSES = {"", "unknown", "none", "n/a", "na", "not specified", "unspecified"}


def _load_catalog() -> list[dict]:
    """Aktif veri seti kataloğu (~5 MB); süreç içinde bir saat önbelleklenir."""
    global _catalog_cache
    with _catalog_lock:
        fetched_at, items = _catalog_cache
        if items and time.monotonic() - fetched_at < _CATALOG_TTL_SECS:
            return items
        logger.info("OpenML veri seti listesi alınıyor...")
        items = fetch_json(_LIST_URL)["data"]["dataset"]
        _catalog_cache = (time.monotonic(), items)
        return items


def _quality(item: dict, name: str) -> Optional[int]:
    for q in item.get("quality") or []:
        if q.get("name") == name:
            try:
                return int(float(q["value"]))
            except (KeyError, TypeError, ValueError):
                return None
    return None


def search_openml(
    intent: ResearchIntent,
    max_results: int = _MAX_SEARCH_RESULTS,
    errors: Optional[list[str]] = None,
) -> list[DatasetCandidate]:
    """
    OpenML'de intent'e göre veri seti arar.

    Arama stratejisi:
    1. Resmi REST API'den tüm aktif veri setlerini al.
    2. Anahtar kelimelere göre isme göre filtrele.
    3. Satır/özellik sayısı kısıtlarını uygula.
    4. Puanı en yüksek max_results adayı döndür.

    Katalog alınamazsa boş liste döner ve `errors` listesine açıklama eklenir.
    """
    try:
        catalog = _load_catalog()
    except (DownloadError, KeyError, TypeError) as exc:
        logger.warning("OpenML liste alınamadı: %s", exc)
        if errors is not None:
            errors.append("openml: kataloğa erişilemedi")
        return []

    # Konu anahtar kelimeleri (ML terimleri içermeyen), yoksa genel keywords kullan.
    topic_kws = intent.topic_keywords or intent.keywords
    terms = [k.lower() for k in (topic_kws + (intent.synonyms or []))]

    candidates: list[DatasetCandidate] = []
    for item in catalog:
        name = str(item.get("name", ""))
        # Seyrek ARFF tablo olarak indirilemez; seçilemeyecek aday listelenmez.
        if str(item.get("format", "")).lower() != "arff":
            continue
        if not any(t in name.lower() for t in terms):
            continue
        rows, features = _quality(item, "NumberOfInstances"), _quality(item, "NumberOfFeatures")
        if intent.row_count_min and (rows or 0) < intent.row_count_min:
            continue
        if intent.row_count_max and rows is not None and rows > intent.row_count_max:
            continue
        if intent.feature_count_min and (features or 0) < intent.feature_count_min:
            continue
        if intent.feature_count_max and features is not None and features > intent.feature_count_max:
            continue

        # NumberOfClasses > 1 → sınıflandırma; = 0 → regresyon olarak yorumla.
        classes = _quality(item, "NumberOfClasses")
        reported_task: Optional[str] = None
        if classes is not None:
            reported_task = "classification" if classes > 1 else "regression"

        candidates.append(DatasetCandidate(
            name=name,
            source="openml",
            source_id=str(int(item["did"])),
            row_count=rows,
            feature_count=features,
            reported_task_type=reported_task,
        ))

    candidates = rank_candidates(candidates, intent)[:max_results]
    logger.info("OpenML: %d aday bulundu (anahtar kelimeler: %s)", len(candidates), intent.keywords)
    return candidates


def _fetch_description(source_id: str, max_retries: int = 3) -> dict:
    data = fetch_json(f"{_API_BASE}/data/{int(source_id)}", max_retries=max_retries)
    try:
        return dict(data["data_set_description"])
    except (KeyError, TypeError, ValueError) as exc:
        raise DownloadError("OpenML beklenmeyen bir metadata yanıtı döndürdü.") from exc


def _names(value) -> list[str]:
    """OpenML çoklu sütun alanları: liste veya virgülle ayrılmış metin."""
    if not value:
        return []
    parts = value if isinstance(value, list) else str(value).split(",")
    return [str(p).strip() for p in parts if str(p).strip()]


def enrich_openml_candidate(candidate: DatasetCandidate) -> DatasetCandidate:
    """Lisans, hedef değişken ve açıklamayı OpenML metadata'sından doldurur."""
    desc = _fetch_description(candidate.source_id, max_retries=1)
    licence = desc.get("licence")
    licence = licence.strip() if isinstance(licence, str) else ""
    text = desc.get("description")
    return candidate.model_copy(update={
        "license": None if licence.lower() in _UNSPECIFIED_LICENSES else licence,
        "license_source": f"{_API_BASE}/data/{int(candidate.source_id)}",
        "default_target": ", ".join(_names(desc.get("default_target_attribute"))) or None,
        "description": candidate.description or (text[:2000] if isinstance(text, str) and text else None),
        "metadata_status": "fetched",
    })


def _read_arff(path: str) -> pd.DataFrame:
    """ARFF dosyasını satır sınırını aşmadan okur."""
    import arff

    def _parse(encoding: str) -> pd.DataFrame:
        with open(path, encoding=encoding) as fh:
            data = arff.load(fh, encode_nominal=False, return_type=arff.DENSE_GEN)
            rows = []
            for row in data["data"]:
                rows.append(row)
                if len(rows) > MAX_ROWS:
                    raise DownloadError(
                        f"Satır sayısı sınırı aşıldı: veri seti {MAX_ROWS} satırdan fazla içeriyor."
                    )
            return pd.DataFrame(rows, columns=[a[0] for a in data["attributes"]])

    try:
        try:
            df = _parse("utf-8")
        except UnicodeDecodeError:
            df = _parse("latin-1")
    except arff.ArffException as exc:
        raise DownloadError("OpenML dosyası bozuk veya ARFF biçiminde değil.") from exc

    # ARFF'ta tüm sayılar ondalık okunur; tam sayı sütunlar CSV'de tam sayı kalsın.
    for col in df.columns[df.dtypes == "float64"]:
        series = df[col]
        if series.notna().all() and (series % 1 == 0).all() and series.abs().max() < 2**53:
            df[col] = series.astype("int64")
    return df


def download_openml_dataset(candidate: DatasetCandidate, storage_dir: str) -> tuple[str, str, Optional[str]]:
    """
    OpenML veri setini güvenli indiriciyle alır ve CSV olarak saklar.

    ARFF dosyası OpenML'in bildirdiği MD5 özetiyle doğrulanır. Kimlik (row id)
    ve yok sayılması bildirilen sütunlar analize sızmaması için çıkarılır.

    Returns:
        (file_path, sha256_hex, default_target_column)

    Raises:
        DownloadError: İndirme, bütünlük doğrulaması veya dönüşüm başarısız olursa.
    """
    logger.info("OpenML dataset_id=%s indiriliyor...", candidate.source_id)
    desc = _fetch_description(candidate.source_id)
    if str(desc.get("format", "")).lower() != "arff":
        raise DownloadError(f"Desteklenmeyen OpenML dosya biçimi: {desc.get('format')!r}.")
    url = str(desc.get("url") or "")
    if url.startswith("http://"):
        url = "https://" + url[len("http://"):]

    tmp_path, _ = download_url_to_tempfile(url, suffix=".arff")
    try:
        expected_md5 = str(desc.get("md5_checksum") or "").lower()
        if expected_md5:
            with open(tmp_path, "rb") as fh:
                actual = hashlib.file_digest(fh, lambda: hashlib.md5(usedforsecurity=False)).hexdigest()
            if actual != expected_md5:
                raise DownloadError("Dosya bütünlüğü doğrulanamadı (MD5 uyuşmuyor).")
        df = _read_arff(tmp_path)
    finally:
        os.unlink(tmp_path)

    targets = _names(desc.get("default_target_attribute"))
    dropped = set(_names(desc.get("row_id_attribute")) + _names(desc.get("ignore_attribute"))) - set(targets)
    df = df.drop(columns=[c for c in df.columns if c in dropped])
    target_col = targets[0] if len(targets) == 1 and targets[0] in df.columns else None

    file_path, sha256 = store_dataframe(df, storage_dir, "openml", candidate.source_id, candidate.name)
    logger.info("OpenML dataset kaydedildi: %s (%d satır)", file_path, len(df))
    return file_path, sha256, target_col
