"""
Gemini kolunun sabit ayarları, bütçesi ve sonuç etiketleri.

Kurallar: docs/deneyler/protokol_gemini.md

  python -m experiments.gemini --lock "gerekçe"   # eki kilitler (onaydan sonra)
"""

from __future__ import annotations

import argparse
import os

from experiments.protocol import ROOT, ProtocolError, lock_protocol, verify_protocol

ADDENDUM_PATH = ROOT / "docs" / "deneyler" / "protokol_gemini.md"
ADDENDUM_LOCK = ROOT / "experiments" / "protocol_lock_gemini.json"

MODEL           = "gemini-3.5-flash-lite"
TEMPERATURE     = 0.0
MAX_RETRIES     = 4
TOTAL_CALLS     = 500
TOTAL_USD       = 1.0
PILOT_CALLS     = 30
PRICE_IN        = 0.30       # USD / 1M girdi token'ı
PRICE_OUT       = 2.50       # USD / 1M çıktı token'ı, düşünme dahil
BLOCK_CALLS     = 100        # hatasız bir blokta en çok 20 koşu × 5 deneme
MIN_RUN_USD     = 0.02       # yeni koşu için ayrılan en düşük pay
MAX_CONSECUTIVE = 3          # art arda sağlayıcı hatasıyla biten koşu

# Yinelenince düzelmeyen istek, kimlik, ödeme ve kota hataları: ızgara durur.
HALT_CODES = {400, 401, 402, 403, 404, 429}

VALID, PROVIDER_ERROR, FALLBACK, RUN_ERROR = "gecerli", "saglayici_hatasi", "yedek_istemci", "kosu_hatasi"
INVALID_OUTPUT = "gecersiz_cikti"

ENVIRONMENT = {
    "LLM_MODEL": MODEL, "LLM_TEMPERATURE": str(TEMPERATURE), "LLM_MAX_RETRIES": str(MAX_RETRIES),
    "LLM_TIMEOUT_SECONDS": "30", "LLM_FALLBACK_ENABLED": "false", "LLM_CACHE_PATH": "", "LLM_SEED": "",
}


def fix_environment() -> None:
    """Protokol ayarlarını ortama yazar; sağlayıcı seçimi ve anahtar kullanıcıdan gelir."""
    os.environ.update(ENVIRONMENT)


def settings() -> dict:
    """config.json dosyasına yazılan ve devam ederken değişemeyen ayarlar."""
    return {
        "model": MODEL, "temperature": TEMPERATURE, "max_retries": MAX_RETRIES, "fallback_enabled": False,
        "cache_enabled": False, "price_in": PRICE_IN, "price_out": PRICE_OUT,
    }


def verify_client(client) -> dict:
    """İstemcinin gerçekten protokol ayarlarıyla kurulduğunu doğrular."""
    info = dict(client.reproducibility_info)
    actual = {
        "model": str(info["model"]).removeprefix("models/"), "temperature": float(info["temperature"]),
        "fallback_enabled": info["fallback_enabled"], "cache_enabled": info["cache_enabled"],
    }
    wrong = {k: v for k, v in actual.items() if v != settings()[k]}
    if client._config.max_retries != MAX_RETRIES:
        wrong["max_retries"] = client._config.max_retries
    if wrong:
        raise ProtocolError(f"Gemini istemcisi protokol ayarlarında değil: {wrong}")
    return actual


def verify_addendum(src_sha256: str) -> str:
    """Ek kilitli olmalı ve koşulacak src/ özetini içermeli."""
    if not ADDENDUM_LOCK.is_file():
        raise ProtocolError("Gemini eki kilitli değil: python -m experiments.gemini --lock \"gerekçe\"")
    current = verify_protocol(ADDENDUM_PATH, ADDENDUM_LOCK)
    if src_sha256 not in ADDENDUM_PATH.read_text(encoding="utf-8"):
        raise ProtocolError("src/ özeti kilitli Gemini ekindekinden farklı.")
    return current


def cost_usd(prompt_tokens: int, output_tokens: int) -> float:
    return (prompt_tokens * PRICE_IN + output_tokens * PRICE_OUT) / 1e6


def label_outcome(record: dict, *, stop_reason: str | None, fallback_used: bool) -> str:
    """
    Koşunun LLM açısından sonucu (yalnızca C ve D).

    stop_reason: öneri alınamadığında istemcinin bildirdiği neden.
    """
    failed_calls = record.get("failed_calls") or 0
    if fallback_used:
        return FALLBACK
    if stop_reason == "invalid_output":
        return INVALID_OUTPUT if record["status"] != "success" else VALID
    if failed_calls and (
        stop_reason not in (None, "none")
        or record.get("termination_reason") in ("time_limit_reached", "llm_call_limit_reached")
        or (record["status"] != "success" and record.get("last_call_failed"))
    ):
        return PROVIDER_ERROR
    return VALID if record["status"] == "success" else RUN_ERROR


def halts_grid(record: dict) -> bool:
    return record.get("llm_outcome") == PROVIDER_ERROR and record.get("last_error_code") in HALT_CODES


class Budget:
    """Çağrı ve maliyet sınırları; önceki çağrılar ve hatalı girişimler dahildir."""

    def __init__(self, max_calls: int, prior_calls: int = 0, max_usd: float = TOTAL_USD, prior_usd: float = 0.0) -> None:
        self.max_calls, self.prior_calls, self.max_usd, self.prior_usd = max_calls, prior_calls, max_usd, prior_usd

    @staticmethod
    def _history(records: list[dict]) -> list[dict]:
        return [item for r in records for item in (r, *r.get("previous_failures", []))]

    def calls(self, records: list[dict]) -> int:
        return self.prior_calls + sum(int(r.get("provider_calls") or 0) for r in self._history(records))

    def usd(self, records: list[dict]) -> float:
        return self.prior_usd + sum(float(r.get("cost_usd") or 0) for r in self._history(records))

    def blocks_run(self, records: list[dict], run_calls: int) -> str | None:
        """Yeni koşu başlatılamıyorsa nedeni."""
        if self.calls(records) + run_calls > self.max_calls:
            return f"çağrı sınırı ({self.calls(records)}/{self.max_calls})"
        reserve = max([MIN_RUN_USD, *(float(r.get("cost_usd") or 0) for r in self._history(records))])
        if self.usd(records) + reserve > self.max_usd:
            return f"maliyet sınırı ({self.usd(records):.4f}/{self.max_usd} USD)"
        return None

    def blocks_seed(self, records: list[dict]) -> str | None:
        remaining = self.max_calls - self.calls(records)
        return f"yeni blok için {BLOCK_CALLS} çağrı gerekir, {remaining} kaldı" if remaining < BLOCK_CALLS else None


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--lock", metavar="GEREKÇE", required=True)
    print(lock_protocol(parser.parse_args().lock, ADDENDUM_PATH, ADDENDUM_LOCK))
