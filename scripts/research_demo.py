"""
Araştırma ajanı CLI demo.

Kullanım:
  python scripts/research_demo.py "Kalp hastalığı sınıflandırması için uygun veri seti bul"
  python scripts/research_demo.py "Ev fiyatı tahmini için regression veri seti bul"

Ortam değişkenleri:
  LLM_PROVIDER=gemini  LLM_API_KEY=...  → Gemini ile niyet çıkarma
  LLM_PROVIDER=stub    (varsayılan)     → Keyword-tabanlı niyet çıkarma
"""

from __future__ import annotations

import logging
import sys
import os

# Proje kökünü sys.path'e ekle (doğrudan çalıştırma için)
_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _root not in sys.path:
    sys.path.insert(0, _root)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

from src.agents.research_agent import ResearchAgent
import src.config as config


def main() -> None:
    if len(sys.argv) < 2:
        print("Kullanım: python scripts/research_demo.py '<sorgu>'")
        print()
        print("Örnek sorgular:")
        print('  "Kalp hastalığı sınıflandırması için uygun veri seti bul"')
        print('  "Ev fiyatı tahmini için regression veri seti bul"')
        sys.exit(1)

    query       = " ".join(sys.argv[1:])
    storage_dir = os.getenv("RESEARCH_STORAGE_DIR", "data/research")

    print(f"\n{'='*60}")
    print(f"Araştırma Sorgusu: {query}")
    print(f"LLM Sağlayıcı   : {os.getenv('LLM_PROVIDER', 'stub')}")
    print(f"Depolama Dizini  : {storage_dir}")
    print(f"Veritabanı       : {config.DB_PATH}")
    print(f"{'='*60}\n")

    agent  = ResearchAgent(storage_dir=storage_dir, db_path=config.DB_PATH)
    result = agent.research(query=query)

    print("\n--- Olay Günlüğü ---")
    for event in result.events:
        print(f"  • {event}")

    print(f"\n--- Sonuç ---")
    print(f"Durum          : {result.status}")
    if result.dataset_id:
        print(f"Dataset ID     : {result.dataset_id}")
    if result.dataset_name:
        print(f"Veri Seti Adı  : {result.dataset_name}")
    if result.source:
        print(f"Kaynak         : {result.source} (id={result.source_dataset_id})")
    if result.row_count:
        print(f"Boyut          : {result.row_count} satır × {result.column_count} sütun")
    if result.suggested_target:
        print(f"Önerilen Hedef : {result.suggested_target}")
    if result.file_path:
        print(f"Dosya Yolu     : {result.file_path}")
    if result.error:
        print(f"Hata           : {result.error}")

    if result.status == "success":
        print(f"\nAnaliz için: POST /analysis/run ile dataset_id={result.dataset_id} kullanabilirsiniz.")
    elif result.status == "partial":
        print(f"\nVeri seti indirildi ancak DB'ye kaydedilemedi. Dosya: {result.file_path}")

    print()
    return result.status == "success"


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
