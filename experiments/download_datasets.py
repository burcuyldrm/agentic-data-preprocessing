"""
EXP-01 — Deney veri setlerini HTTPS üzerinden indirir ve SHA-256 ile doğrular.

  python -m experiments.download_datasets            # indir + doğrula
  python -m experiments.download_datasets --verify   # yalnızca yerel dosyaları doğrula

Ham dosya (raw_sha256) ve ondan deterministik olarak üretilen CSV (csv_sha256)
datasets.json ile karşılaştırılır; uyuşmazlıkta dosya kullanılmaz.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd

BASE_DIR      = Path(__file__).resolve().parent
MANIFEST_PATH = BASE_DIR / "datasets.json"
DATA_DIR      = BASE_DIR / "data"

ALLOWED_HOSTS = {"openml.org", "www.openml.org", "api.openml.org", "data.openml.org", "archive.ics.uci.edu"}
MAX_BYTES     = 50 * 1024 * 1024
MAX_ROWS      = 50_000
MAX_REDIRECTS = 3


class DatasetError(RuntimeError):
    """İndirme veya bütünlük doğrulama hatası."""


def load_manifest(path: Path = MANIFEST_PATH) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["datasets"]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def check_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        raise DatasetError(f"İzin verilmeyen adres (yalnızca HTTPS ve bilinen kaynaklar): {url}")


def fetch(url: str) -> bytes:
    """Her yönlendirmeyi izin listesine göre denetleyerek indirir."""
    import requests

    for _ in range(MAX_REDIRECTS + 1):
        check_url(url)
        with requests.get(url, timeout=120, stream=True, allow_redirects=False) as resp:
            if resp.is_redirect:
                url = requests.compat.urljoin(url, resp.headers["Location"])
                continue
            resp.raise_for_status()
            chunks, size = [], 0
            for chunk in resp.iter_content(65536):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise DatasetError(f"Dosya boyutu sınırı aşıldı: {url}")
                chunks.append(chunk)
            return b"".join(chunks)
    raise DatasetError(f"Çok fazla yönlendirme: {url}")


def parse_raw(raw: bytes, fmt: str) -> pd.DataFrame:
    if fmt == "csv":
        return pd.read_csv(io.BytesIO(raw))
    if fmt == "arff":
        import arff

        doc = arff.loads(raw.decode("utf-8"))
        return pd.DataFrame(doc["data"], columns=[a[0] for a in doc["attributes"]])
    raise DatasetError(f"Bilinmeyen biçim: {fmt}")


def to_csv_bytes(raw: bytes, spec: dict) -> bytes:
    """Ham dosyadan deney CSV'sini üretir (yalnızca belgelenmiş sütunlar çıkarılır)."""
    df = parse_raw(raw, spec["format"])
    drop = list(spec["dropped_columns"])
    missing = [c for c in [*drop, spec["target"]] if c not in df.columns]
    if missing:
        raise DatasetError(f"{spec['name']}: beklenen sütunlar yok: {missing}")
    df = df.drop(columns=drop)
    if len(df) > MAX_ROWS:
        raise DatasetError(f"{spec['name']}: satır sınırı aşıldı ({len(df)}).")
    return df.to_csv(index=False, lineterminator="\n").encode("utf-8")


def _expect(name: str, kind: str, expected: str, actual: str) -> None:
    if expected != actual:
        raise DatasetError(f"{name}: {kind} SHA-256 uyuşmuyor (beklenen {expected}, bulunan {actual}).")


def csv_path(spec: dict, data_dir: Path = DATA_DIR) -> Path:
    return Path(data_dir) / f"{spec['name']}.csv"


def verify_local(spec: dict, data_dir: Path = DATA_DIR) -> Path:
    path = csv_path(spec, data_dir)
    if not path.is_file():
        raise DatasetError(f"{spec['name']}: dosya yok; önce experiments.download_datasets çalıştırın.")
    _expect(spec["name"], "CSV", spec["csv_sha256"], sha256_file(path))
    return path


def download(spec: dict, data_dir: Path = DATA_DIR, fetcher=fetch) -> Path:
    try:
        return verify_local(spec, data_dir)
    except DatasetError:
        pass
    raw = fetcher(spec["download_url"])
    _expect(spec["name"], "ham dosya", spec["raw_sha256"], sha256_bytes(raw))
    data = to_csv_bytes(raw, spec)
    _expect(spec["name"], "CSV", spec["csv_sha256"], sha256_bytes(data))
    path = csv_path(spec, data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--verify", action="store_true", help="İndirme yapma; yerel dosyaları doğrula.")
    args = parser.parse_args(argv)
    failed = 0
    for spec in load_manifest():
        try:
            path = verify_local(spec) if args.verify else download(spec)
            print(f"TAMAM  {spec['name']:<20} {path}")
        except Exception as exc:  # her veri seti bağımsız raporlanır
            failed += 1
            print(f"HATA   {spec['name']:<20} {exc}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
