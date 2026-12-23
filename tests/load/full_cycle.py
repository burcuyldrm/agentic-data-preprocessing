"""
NFR-03 ölçümü: 50.000 satırlık veri setinde tam değerlendirme döngüsünün süresi.

Sentetik (~20 sütun, sayısal + kategorik, eksik değerli) bir veri seti üretir ve
Orchestrator'ı Mod C ile süreç içinde çalıştırır. Strateji önericisi açıkça
StubLLMClient'tır; ücretli LLM çağrısı yapılmaz, dolayısıyla süreye gerçek bir
sağlayıcının gecikmesi dahil değildir.

  python tests/load/full_cycle.py --rows 50000 --json sonuc.json

Çıkış kodu: hedef süre aşılırsa veya çalışma tamamlanmazsa 1.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import numpy as np
import pandas as pd

from src.llm_client import StubLLMClient
from src.orchestration.config import OrchestratorConfig
from src.orchestration.runner import Orchestrator

TARGET_SECONDS = 600.0


def make_dataset(rows: int, seed: int) -> pd.DataFrame:
    """Müşteri kaybı benzeri veri: 12 sayısal + 7 kategorik özellik + ikili hedef."""
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({
        "yas": rng.integers(18, 80, rows).astype(float),
        "aylik_gelir": rng.lognormal(8.5, 0.5, rows).round(2),
        "kredi_puani": rng.normal(650, 90, rows).clip(300, 850).round(),
        "uyelik_ay": rng.exponential(36, rows).round(),
        "urun_sayisi": rng.poisson(2, rows).astype(float),
        "destek_talebi": rng.poisson(1.2, rows).astype(float),
        "aylik_kullanim": rng.gamma(2, 40, rows).round(2),
        "gecikme_gun": rng.exponential(4, rows).round(1),
        "bakiye": rng.normal(20000, 15000, rows).round(2),
        "oturum_suresi": rng.gamma(3, 6, rows).round(2),
        "indirim_orani": rng.beta(2, 8, rows).round(3),
        "memnuniyet": rng.integers(1, 11, rows).astype(float),
        "sehir": rng.choice([f"sehir_{i:02d}" for i in range(30)], rows),
        "sozlesme": rng.choice(["aylik", "yillik", "iki_yillik"], rows, p=[0.55, 0.3, 0.15]),
        "odeme": rng.choice(["kart", "havale", "otomatik", "nakit"], rows),
        "cinsiyet": rng.choice(["K", "E"], rows),
        "kanal": rng.choice(["web", "mobil", "magaza", "cagri"], rows),
        "segment": rng.choice(["bireysel", "kobi", "kurumsal"], rows, p=[0.7, 0.2, 0.1]),
        "cihaz": rng.choice(["ios", "android", "masaustu"], rows),
    })
    logit = (
        -0.9 - 0.02 * df["uyelik_ay"] + 0.35 * df["destek_talebi"] + 0.05 * df["gecikme_gun"]
        - 0.12 * df["memnuniyet"] + 0.9 * (df["sozlesme"] == "aylik") + rng.normal(0, 0.8, rows)
    )
    df["ayrildi"] = np.where(rng.random(rows) < 1 / (1 + np.exp(-logit)), "evet", "hayir")
    # Eksik değerler yalnızca özelliklerde
    for col, rate in {"aylik_gelir": 0.08, "kredi_puani": 0.05, "bakiye": 0.12,
                      "oturum_suresi": 0.03, "sehir": 0.04, "odeme": 0.06}.items():
        df.loc[rng.random(rows) < rate, col] = np.nan
    return df


def peak_rss_mb() -> float:
    """Süreç ve varsa alt süreçlerinin tepe RSS'i (macOS bayt, Linux KB döndürür)."""
    unit = 1024 * 1024 if sys.platform == "darwin" else 1024
    return sum(resource.getrusage(w).ru_maxrss
               for w in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)) / unit


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rows", type=int, default=50_000)
    ap.add_argument("--mode", choices=list("ABCD"), default="C")
    ap.add_argument("--attempts", type=int, default=5)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--json", help="Sonucun yazılacağı dosya")
    args = ap.parse_args()

    with tempfile.TemporaryDirectory(prefix="adi-olcum-") as tmp:
        df = make_dataset(args.rows, args.seed)
        csv_path = os.path.join(tmp, "olcum.csv")
        df.to_csv(csv_path, index=False)
        csv_mb, columns = os.path.getsize(csv_path) / 1e6, df.shape[1]
        del df
        rss_before = peak_rss_mb()

        orch = Orchestrator(
            llm_client=StubLLMClient(),
            config=OrchestratorConfig(max_attempts=args.attempts, experiment_mode=args.mode,
                                      random_seed=args.seed),
        )
        t0 = time.perf_counter()
        result = orch.run(csv_path, "ayrildi", os.path.join(tmp, "olcum.db"))
        elapsed = time.perf_counter() - t0

    out = {
        "satir": args.rows, "sutun": columns, "csv_mb": round(csv_mb, 2),
        "mod": args.mode, "azami_deneme": args.attempts,
        "durum": result.status, "hata": result.error_message,
        "sure_sn": round(elapsed, 2), "hedef_sn": TARGET_SECONDS,
        "gerceklesen_deneme": len(result.attempts),
        "deneme_sureleri_sn": [round(a.duration_seconds, 2) for a in result.attempts],
        "sonlanma_nedeni": result.termination_reason,
        "strateji_onerisi_cagrisi": result.total_llm_calls,
        "gercek_saglayici_cagrisi": result.provider_calls,
        "tepe_bellek_mb": round(peak_rss_mb(), 1),
        "baslangic_tepe_bellek_mb": round(rss_before, 1),
        "metrik": result.primary_metric, "en_iyi_cv": result.best_cv_score,
        "ortam": {"python": platform.python_version(), "platform": platform.platform(),
                  "cekirdek": os.cpu_count(), "OMP_NUM_THREADS": os.getenv("OMP_NUM_THREADS")},
    }
    text = json.dumps(out, ensure_ascii=False, indent=2)
    print(text)
    if args.json:
        Path(args.json).write_text(text + "\n", encoding="utf-8")
    return 0 if result.status == "completed" and elapsed <= TARGET_SECONDS else 1


if __name__ == "__main__":
    sys.exit(main())
