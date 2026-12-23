"""
Mod D için veri-seti-dışarıda-bırak bellek havuzu.

Havuz, diğer veri setlerinin aynı tohumdaki Mod C koşularından dışa aktarılan
memory_experiences satırlarından kurulur. Test skorlarının bulunduğu
analysis_reports tablosu hiç okunmaz ve kopyalanmaz.
"""

from __future__ import annotations

from src.datasets.repository import save_dataset
from src.memory import create_analysis_run
from src.persistence.db import init_db

from experiments.gemini import FALLBACK, PROVIDER_ERROR
from experiments.protocol import ProtocolError

EXCLUDED_OUTCOMES = {PROVIDER_ERROR, FALLBACK}

# Yeni havuzda yeniden atanan sütunlar.
_REMAPPED = {"id", "dataset_id", "analysis_run_id", "user_id"}


def export_experiences(db_path: str, run_id: int) -> list[dict]:
    """Bir koşunun bellek satırlarını dışa aktarır (yalnızca CV bilgisi)."""
    conn = init_db(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM memory_experiences WHERE analysis_run_id = ? ORDER BY attempt_number, id", (run_id,)
        ).fetchall()
        return [{k: row[k] for k in row.keys() if k not in _REMAPPED} for row in rows]
    finally:
        conn.close()


def select_sources(c_records: list[dict], target_dataset: str, target_hash: str, seed: int) -> list[dict]:
    """Hedef veri setini ad ve içerik özetiyle dışlar; yalnızca aynı tohumun C koşularını kabul eder."""
    sources = []
    for rec in c_records:
        if rec["mode"] != "C" or rec["seed"] != seed:
            raise ProtocolError("Bellek havuzuna yalnızca aynı tohumdaki Mod C koşuları girebilir.")
        if rec["dataset"] == target_dataset or rec["csv_sha256"] == target_hash:
            continue
        if rec.get("llm_outcome") in EXCLUDED_OUTCOMES:
            continue  # sağlayıcı hatasıyla yarım kalan koşu deneyim sayılmaz
        sources.append(rec)
    return sources


def build_pool(db_path: str, sources: list[dict], target_hash: str) -> dict:
    """Taze bir veritabanında havuzu kurar ve izolasyonunu doğrular."""
    conn = init_db(db_path)
    try:
        inserted = 0
        for rec in sources:
            rows = rec.get("memory_rows") or []
            if not rows:
                continue
            dataset_id = save_dataset(conn, {
                "name": rec["dataset"], "file_path": f"{rec['dataset']}.csv", "file_hash": rec["csv_sha256"],
                # Açık kaynaklı setlerin adı maskelenmez; koşucunun izolasyon denetimi bu ada bakar.
                "source": str(rec.get("source") or "openml").lower(),
            })
            run_id = create_analysis_run(
                conn, dataset_id=dataset_id, user_request="bellek havuzu kaynağı",
                experiment_mode="C", random_seed=rec["seed"],
            )
            conn.execute("UPDATE analysis_runs SET status = 'completed' WHERE id = ?", (run_id,))
            for row in rows:
                values = {**row, "dataset_id": dataset_id, "analysis_run_id": run_id, "user_id": 1}
                columns = ", ".join(values)
                marks = ", ".join("?" for _ in values)
                conn.execute(f"INSERT INTO memory_experiences ({columns}) VALUES ({marks})", tuple(values.values()))
                inserted += 1
        conn.commit()
        leaked = conn.execute(
            "SELECT COUNT(*) FROM memory_experiences WHERE dataset_hash = ?", (target_hash,)
        ).fetchone()[0]
        reports = conn.execute("SELECT COUNT(*) FROM analysis_reports").fetchone()[0]
        if leaked or reports:
            raise ProtocolError("Bellek izolasyonu ihlali: havuzda hedef veri seti veya test raporu var.")
        return {"source_datasets": [r["dataset"] for r in sources if r.get("memory_rows")], "rows": inserted}
    finally:
        conn.close()
