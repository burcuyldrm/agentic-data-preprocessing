"""
FR-02 / FR-03 — Otonom Araştırma Ajanı.

Kullanıcı doğal dil sorgusunu alır:
  1. LLM ile yapılandırılmış niyet çıkarır.
  2. OpenML ve UCI'da gerçek veri setleri arar.
  3. Adayları puanlar ve sıralar.
  4. En iyi adayı güvenli biçimde indirir ve doğrular.
  5. Veri setini datasets tablosuna kaydeder.
  6. Mevcut analiz boru hattına teslim edilecek dataset_id döndürür.

Fallback politikası:
  - LLM_FALLBACK_ENABLED=false (veya allow_llm_fallback=False):
    Gerçek sağlayıcı başarısız olursa agent DURUR ve degraded hata döndürür.
    Stub ikamesi yapılmaz.
  - LLM_FALLBACK_ENABLED=true (veya allow_llm_fallback=True, varsayılan):
    Gerçek sağlayıcı başarısız olursa StubLLMClient keyword extraction kullanılır
    ve llm_intent_degraded=True raporlanır.
"""

from __future__ import annotations

import logging
import os
from typing import Optional

from src.agents.openml_provider import download_openml_dataset, search_openml
from src.agents.ranker import rank_candidates
from src.agents.schemas import DatasetCandidate, ResearchIntent, ResearchResult
from src.agents.uci_provider import download_uci_dataset, search_uci
from src.agents.validator import ValidationError, compute_file_hash, register_dataset, validate_csv
from src.llm_client import LLMClient, StubLLMClient, create_llm_client
from src.persistence.db import init_db

logger = logging.getLogger(__name__)

_DEFAULT_STORAGE_DIR = "data/research"
_LLM_BUDGET_RESEARCH = 2  # Niyet çıkarma için ayrılan maksimum LLM çağrısı


class ResearchAgent:
    """
    Otonom veri seti araştırma ajanı.

    Parametreler:
        llm_client:         LLM istemcisi (varsayılan: ortam değişkenlerine göre oluşturulur).
        storage_dir:        İndirilen CSV'lerin kalıcı depolama dizini.
        db_path:            SQLite veritabanı yolu.
        allow_llm_fallback: Gerçek LLM başarısız olunca stub ikamesine izin ver.
                            None ise LLM_FALLBACK_ENABLED ortam değişkeninden okunur.
    """

    def __init__(
        self,
        llm_client: Optional[LLMClient] = None,
        storage_dir: str = _DEFAULT_STORAGE_DIR,
        db_path: Optional[str] = None,
        allow_llm_fallback: Optional[bool] = None,
    ) -> None:
        self.llm         = llm_client or create_llm_client()
        self.storage_dir = storage_dir
        self.db_path     = db_path

        if allow_llm_fallback is None:
            raw = os.getenv("LLM_FALLBACK_ENABLED", "true").lower().strip()
            self.allow_llm_fallback = raw in ("1", "true", "yes")
        else:
            self.allow_llm_fallback = allow_llm_fallback

    def research(
        self,
        query: str,
        db_path: Optional[str] = None,
    ) -> ResearchResult:
        """
        Araştırma sorgusunu çalıştırır ve bulgu sonucunu döndürür.

        Args:
            query:   "Kalp hastalığı sınıflandırması için uygun veri seti bul."
            db_path: SQLite DB yolu (yoksa self.db_path kullanılır).

        Returns:
            ResearchResult — başarılı olursa dataset_id ve all_candidates içerir.
        """
        effective_db = db_path or self.db_path
        events: list[str] = []

        provider_name = type(self.llm).__name__

        # 1. Niyet çıkarma
        events.append("Adım 1: LLM ile araştırma niyeti çıkarılıyor.")
        intent, llm_degraded = self._extract_intent(query, events, provider_name)
        if intent is None:
            return ResearchResult(
                status="failed",
                events=events,
                llm_provider_used=provider_name,
                llm_intent_degraded=True,
                error=(
                    f"LLM niyet çıkarma başarısız ({provider_name}). "
                    "LLM_FALLBACK_ENABLED=false — stub ikamesi yapılmadı."
                ),
            )

        # 2. Paralel kaynak araması
        events.append(
            f"Adım 2: OpenML ve UCI'da '{intent.task_type}' veri seti aranıyor "
            f"(anahtar kelimeler: {intent.keywords})."
        )
        openml_candidates = self._search_source("openml", intent, events)
        uci_candidates    = self._search_source("uci",    intent, events)
        all_candidates    = openml_candidates + uci_candidates

        if not all_candidates:
            return ResearchResult(
                status="failed",
                events=events,
                llm_provider_used=provider_name,
                llm_intent_degraded=llm_degraded,
                total_candidates_found=0,
                candidates_shown=0,
                error="Hiçbir kaynaktan aday veri seti bulunamadı.",
            )

        total_found = len(all_candidates)
        events.append(f"Toplam {total_found} aday bulundu (OpenML: {len(openml_candidates)}, UCI: {len(uci_candidates)}).")

        # 3. Puanlama ve sıralama
        events.append("Adım 3: Adaylar puanlanıyor ve sıralanıyor.")
        ranked = rank_candidates(all_candidates, intent)

        # FR-02: Tüm adayları listele (en fazla 10, tam liste all_candidates'ta)
        shown_count = min(len(ranked), 10)
        candidate_summary = ", ".join(
            f"{c.name}[{c.source}](puan={c.score:.2f})"
            for c in ranked[:shown_count]
        )
        events.append(f"Sıralı adaylar ({shown_count}/{total_found}): {candidate_summary}")

        # 4. İndirme — üst 5 adayı dene, ilk başarılıda dur
        events.append("Adım 4: En iyi aday indirilip doğrulanıyor.")
        for candidate in ranked[:5]:
            result = self._try_download_and_register(
                candidate, intent, effective_db, events
            )
            if result is not None:
                result.all_candidates         = ranked
                result.total_candidates_found = total_found
                result.candidates_shown       = shown_count
                result.llm_provider_used      = provider_name
                result.llm_intent_degraded    = llm_degraded
                return result

        return ResearchResult(
            status="failed",
            events=events,
            llm_provider_used=provider_name,
            llm_intent_degraded=llm_degraded,
            all_candidates=ranked,
            total_candidates_found=total_found,
            candidates_shown=shown_count,
            error="Sıralı adayların hiçbiri indirilemedi veya doğrulanamadı.",
        )

    # ----------------------------------------------------------------
    # Özel yardımcı metotlar
    # ----------------------------------------------------------------

    def _extract_intent(
        self,
        query: str,
        events: list[str],
        provider_name: str,
    ) -> tuple[Optional[ResearchIntent], bool]:
        """
        LLM'den niyet çıkarır.

        Returns:
            (intent, degraded) — degraded=True ise stub fallback kullanıldı.
            intent=None ise fallback izni yok veya stub da başarısız oldu.
        """
        is_stub = isinstance(self.llm, StubLLMClient)

        self.llm.begin_session(_LLM_BUDGET_RESEARCH)
        raw = self.llm.extract_research_intent(query)

        if raw is not None:
            intent = self._parse_intent(raw, events)
            if intent is not None:
                events.append(
                    f"Niyet çıkarıldı ({provider_name}): "
                    f"task_type={intent.task_type}, keywords={intent.keywords}"
                )
                return intent, False

        # Stub başarısız oldu (beklenmeyen durum)
        if is_stub:
            events.append(f"[HATA] {provider_name}: niyet çıkarma None döndürdü.")
            return None, True

        # Gerçek sağlayıcı başarısız oldu
        if not self.allow_llm_fallback:
            events.append(
                f"[DEGRADED] {provider_name}: LLM niyet çıkarma başarısız. "
                "LLM_FALLBACK_ENABLED=false — stub ikamesi yapılmıyor."
            )
            return None, True

        # Fallback izni var
        events.append(
            f"[DEGRADED] {provider_name}: LLM niyet çıkarma başarısız; "
            "stub keyword fallback aktif (LLM_FALLBACK_ENABLED=true)."
        )
        stub     = StubLLMClient()
        raw_stub = stub.extract_research_intent(query)
        if raw_stub is None:
            events.append("[HATA] Stub fallback da başarısız oldu.")
            return None, True

        intent = self._parse_intent(raw_stub, events)
        if intent is not None:
            events.append(
                f"Stub fallback niyeti: task_type={intent.task_type}, keywords={intent.keywords}"
            )
        return intent, True

    def _parse_intent(self, raw: dict, events: list[str]) -> Optional[ResearchIntent]:
        try:
            return ResearchIntent(**raw)
        except Exception as exc:
            events.append(f"Niyet doğrulama hatası: {exc}")
            return None

    def _search_source(
        self,
        source: str,
        intent: ResearchIntent,
        events: list[str],
    ) -> list[DatasetCandidate]:
        try:
            if source == "openml":
                return search_openml(intent)
            else:
                return search_uci(intent)
        except Exception as exc:
            events.append(f"{source.upper()} arama hatası: {exc}")
            return []

    def _try_download_and_register(
        self,
        candidate: DatasetCandidate,
        intent: ResearchIntent,
        db_path: Optional[str],
        events: list[str],
    ) -> Optional[ResearchResult]:
        """
        Tek bir adayı indirir, doğrular ve kaydeder.

        Returns:
            ResearchResult (başarılı) veya None (bu aday başarısız, sonrakini dene).
        """
        events.append(f"İndirme deneniyor: {candidate.name} (kaynak={candidate.source}, id={candidate.source_id})")

        try:
            if candidate.source == "openml":
                file_path, file_hash, suggested_target = download_openml_dataset(
                    candidate, self.storage_dir
                )
            else:
                file_path, file_hash, suggested_target = download_uci_dataset(
                    candidate, self.storage_dir
                )
        except Exception as exc:
            events.append(f"İndirme hatası ({candidate.name}): {exc}")
            return None

        try:
            df = validate_csv(file_path)
        except ValidationError as exc:
            events.append(f"CSV doğrulama hatası ({candidate.name}): {exc}")
            return None

        events.append(
            f"Doğrulama başarılı: {len(df)} satır, {len(df.columns)} sütun, "
            f"sha256={file_hash[:12]}..."
        )

        if db_path is None:
            events.append("DB yolu belirtilmedi; veri seti kayıt atlandı.")
            return ResearchResult(
                status="partial",
                dataset_name=candidate.name,
                source=candidate.source,
                source_dataset_id=candidate.source_id,
                file_path=file_path,
                row_count=len(df),
                column_count=len(df.columns),
                suggested_target=suggested_target,
                events=events,
            )

        try:
            conn       = init_db(db_path)
            dataset_id = register_dataset(
                conn, candidate, file_path, file_hash, df,
                suggested_target=suggested_target,
                storage_dir=self.storage_dir,
            )
            conn.close()
        except Exception as exc:
            events.append(f"Veritabanı kayıt hatası ({candidate.name}): {exc}")
            return None

        events.append(f"Veri seti kaydedildi: dataset_id={dataset_id}")
        return ResearchResult(
            status="success",
            dataset_id=dataset_id,
            dataset_name=candidate.name,
            source=candidate.source,
            source_dataset_id=candidate.source_id,
            file_path=file_path,
            row_count=len(df),
            column_count=len(df.columns),
            suggested_target=suggested_target,
            events=events,
        )
