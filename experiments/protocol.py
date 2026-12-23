"""
Deney protokolünün sabitleri ve kilidi.

Sabitler docs/deneyler/protokol.md ile aynıdır. Belgenin SHA-256 özeti
protocol_lock.json dosyasında tutulur; koşucu ve analiz özet uyuşmazsa durur.

  python -m experiments.protocol --lock "gerekçe"   # yeni kilit kaydı ekler
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT          = Path(__file__).resolve().parents[1]
PROTOCOL_PATH = ROOT / "docs" / "deneyler" / "protokol.md"
LOCK_PATH     = Path(__file__).resolve().parent / "protocol_lock.json"

MODES           = ("A", "B", "C", "D")
SEEDS           = (42, 123, 456, 789, 2024)
SMOKE_SEED      = 7
MAX_ATTEMPTS    = 5
MAX_NO_IMPROVE  = 2
TIME_LIMIT_SECS = 600.0
MAX_LLM_CALLS   = 15
N_CV_SPLITS     = 5

ALPHA               = 0.05
EQUIVALENCE_MARGIN  = 0.01
IMPROVEMENT_TARGET  = 0.02
SUCCESS_RATE_TARGET = 0.95
MIN_COMMON_SEEDS    = 3
ZERO_TOLERANCE      = 1e-9
# Eksik değerleri tohum 42 permütasyonuyla yerleştirilmiş veri seti (protokol 11. bölüm).
ATYPICAL_CELL       = ("california_housing", 42)
BOOTSTRAP_REPEATS   = 10_000
BOOTSTRAP_SEED      = 20261223


class ProtocolError(RuntimeError):
    """Protokol belgesi kilitle uyuşmuyor veya kural ihlali var."""


def protocol_hash(path: Path = PROTOCOL_PATH) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def verify_protocol(path: Path = PROTOCOL_PATH, lock_path: Path = LOCK_PATH) -> str:
    """Belge son kilit kaydıyla eşleşiyorsa özetini döndürür."""
    current = protocol_hash(path)
    entries = json.loads(Path(lock_path).read_text(encoding="utf-8"))["entries"]
    if entries[-1]["sha256"] != current:
        raise ProtocolError(
            "Protokol belgesi kilitli sürümden farklı. Değişikliği 12. bölüme yazıp "
            "python -m experiments.protocol --lock ile kaydedin."
        )
    return current


def lock_protocol(reason: str, path: Path = PROTOCOL_PATH, lock_path: Path = LOCK_PATH) -> dict:
    """Önceki kayıtları silmeden yeni kilit kaydı ekler."""
    lock_path = Path(lock_path)
    entries = json.loads(lock_path.read_text(encoding="utf-8"))["entries"] if lock_path.exists() else []
    entry = {
        "sha256": protocol_hash(path),
        "locked_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "reason": reason,
    }
    if not entries or entries[-1]["sha256"] != entry["sha256"]:
        entries.append(entry)
        lock_path.write_text(json.dumps({"entries": entries}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return entries[-1]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--lock", metavar="GEREKÇE", help="Güncel belge için kilit kaydı ekle.")
    args = parser.parse_args()
    print(lock_protocol(args.lock) if args.lock else verify_protocol())
