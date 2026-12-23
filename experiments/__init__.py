"""
Akademik deney altyapısı (EXP-01, EXP-02, EXP-03).

DENEY_KOD_KOKU ortam değişkeni verilirse `src` paketi o klasördeki dondurulmuş
kopyadan yüklenir; verilmezse depo kökü kullanılır. Bu dosya işçi süreçlerinde
de `src`'den önce çalıştığı için seçim bütün süreçlerde aynıdır.
"""

import os
import sys
from pathlib import Path

CODE_ROOT = Path(os.environ.get("DENEY_KOD_KOKU") or Path(__file__).resolve().parents[1]).resolve()

if os.environ.get("DENEY_KOD_KOKU") and str(CODE_ROOT) != sys.path[0]:
    if "src" in sys.modules:
        raise RuntimeError("src, dondurulmuş kopya seçilmeden önce yüklenmiş.")
    sys.path.insert(0, str(CODE_ROOT))


def verify_code_root() -> str:
    """src'nin gerçekten CODE_ROOT altından yüklendiğini doğrular; dosya yolunu döndürür."""
    import src.llm_client

    path = Path(src.llm_client.__file__).resolve()
    if path != CODE_ROOT / "src" / "llm_client.py":
        raise RuntimeError(f"src beklenen klasörden yüklenmedi: {path} (beklenen kök {CODE_ROOT})")
    return str(path)
