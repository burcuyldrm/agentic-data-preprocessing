"""
FR-02 / FR-03 — Otonom Araştırma Ajanı.

Kullanıcı doğal dil sorgusunu alır:
  1. LLM ile yapılandırılmış niyet çıkarır (slot 1).
  2. OpenML ve UCI'da gerçek veri setleri arar.
  3. Adayları deterministik çok kriterli puanlama ile sıralar.
  4. LLM ile en iyi 5 adayı yeniden değerlendirir (slot 2).
  5. Anlamsal doğrulama: indirilen veri seti konu ile ilgili mi kontrol eder.
  6. Veri setini datasets tablosuna kaydeder.
  7. Mevcut analiz boru hattına teslim edilecek dataset_id döndürür.

LLM bütçesi: en fazla 4 çağrı → niyet çıkarma, aday değerlendirme ve geçici hatalarda yeniden deneme.

Fallback politikası:
  - LLM_FALLBACK_ENABLED=false: Gerçek sağlayıcı başarısız olursa agent DURUR.
  - LLM_FALLBACK_ENABLED=true (varsayılan): Stub keyword fallback aktif olur.

Güvenlik:
  - storage_dir: ".." içeren yollar reddedilir (path traversal koruması).
  - Anlamsal doğrulama: konuyla alakasız veri seti başarılı sonuç olarak kaydedilmez.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

import pandas as pd

from src.agents.downloader import DownloadError
from src.agents.openml_provider import (
    download_openml_dataset, enrich_openml_candidate, search_openml,
)
from src.agents.ranker import rank_candidates
from src.agents.schemas import DatasetCandidate, ResearchIntent, ResearchResult
from src.agents.uci_provider import download_uci_dataset, enrich_uci_candidate, search_uci
from src.agents.validator import (
    MAX_ROWS, ValidationError, compute_file_hash, find_dataset_by_hash, register_dataset, validate_csv,
)
from src.llm_client import LLMClient, StubLLMClient, create_llm_client
from src.persistence.db import init_db

logger = logging.getLogger(__name__)

_DEFAULT_STORAGE_DIR = "data/research"
_LLM_BUDGET_RESEARCH = 4  # niyet + aday değerlendirme; kalanı geçici hatalarda yeniden deneme

# Aday başına bir metadata isteği gerektiğinden yalnızca gösterilecek adaylar sorgulanır.
_SHOWN_CANDIDATES     = 10
_MAX_METADATA_LOOKUPS = 20
_METADATA_WORKERS     = 5

# Varyant son ekleri: Diabetes130US_seed_0_nrows_2000 → diabetes130us
_VARIANT_SUFFIX  = re.compile(r'[_-](?:seed|nrows|sample|fold|split|v)\d*$', re.IGNORECASE)
_NUMERIC_SUFFIX  = re.compile(r'[_-]\d+$')


def _family_name(name: str) -> str:
    """Dataset adından varyant son eklerini (seed/nrows/sayı) iteratif olarak sıyırır."""
    s = name.lower()
    prev = None
    while prev != s:
        prev = s
        s = _VARIANT_SUFFIX.sub('', s)
        s = _NUMERIC_SUFFIX.sub('', s)
    return s


def enrich_candidate(candidate: DatasetCandidate) -> DatasetCandidate:
    """Adayın lisans/hedef/boyut bilgisini kaynağından alır; alınamazsa bunu açıkça işaretler."""
    enrich = enrich_openml_candidate if candidate.source == "openml" else enrich_uci_candidate
    try:
        return enrich(candidate)
    except Exception as exc:
        logger.warning("Aday metadata'sı alınamadı (%s:%s): %s", candidate.source, candidate.source_id, exc)
        return candidate.model_copy(update={"metadata_status": "unavailable"})


def _diversify_candidates(
    candidates: list[DatasetCandidate],
    max_per_family: int = 2,
) -> list[DatasetCandidate]:
    """
    Aynı veri seti ailesinden (örn. Diabetes130US_seed_0…N) en fazla max_per_family aday tutar.

    Orijinal sırayı korur; ilk gelen kalır.
    """
    family_counts: dict[str, int] = {}
    result: list[DatasetCandidate] = []
    for c in candidates:
        family = _family_name(c.name)
        count  = family_counts.get(family, 0)
        if count < max_per_family:
            family_counts[family] = count + 1
            result.append(c)
    return result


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
        emit=None,
    ) -> None:
        self.llm         = llm_client or create_llm_client()
        self.storage_dir = self._safe_storage_dir(storage_dir)
        self.db_path     = db_path
        self._emit_cb    = emit
        self._last_assessments: list[dict] = []
        self._rejected: list[dict] = []

        if allow_llm_fallback is None:
            raw = os.getenv("LLM_FALLBACK_ENABLED", "true").lower().strip()
            self.allow_llm_fallback = raw in ("1", "true", "yes")
        else:
            self.allow_llm_fallback = allow_llm_fallback

    def _emit(self, event_type: str, message: str, payload: Optional[dict] = None) -> None:
        if self._emit_cb is None:
            return
        try:
            self._emit_cb("research", event_type, message, payload)
        except Exception as exc:  # olay yayını araştırmayı durdurmaz
            logger.warning("Araştırma olayı yayımlanamadı: %s", exc)

    def _reject(self, candidate: DatasetCandidate, stage: str, reason: str) -> None:
        entry = {
            "name": candidate.name, "source": candidate.source,
            "source_id": candidate.source_id, "stage": stage, "reason": reason,
        }
        self._rejected.append(entry)
        self._emit("candidate_rejected", f"Aday reddedildi: {candidate.name} — {reason}", entry)

    @staticmethod
    def _apply_constraints(intent: ResearchIntent, constraints: Optional[dict]) -> ResearchIntent:
        """Kullanıcının arayüzde girdiği kısıtlar ZORUNLUDUR ve LLM niyetini ezer."""
        if not constraints:
            return intent
        updates = {}
        for key in ("row_count_min", "row_count_max", "feature_count_min", "feature_count_max"):
            value = constraints.get(key)
            if value not in (None, "", 0):
                updates[key] = int(value)
        task = constraints.get("task_type")
        if task in ("classification", "regression"):
            updates["task_type"] = task
        if constraints.get("expected_target_variable"):
            updates["expected_target_variable"] = str(constraints["expected_target_variable"])
        return intent.model_copy(update=updates) if updates else intent

    def research(
        self,
        query: str,
        db_path: Optional[str] = None,
        *,
        constraints: Optional[dict] = None,
        sources: Optional[list[str]] = None,
        search_only: bool = False,
        llm_budget: int = _LLM_BUDGET_RESEARCH,
        require_target: bool = False,
        user_target: Optional[str] = None,
    ) -> ResearchResult:
        """
        Araştırma sorgusunu çalıştırır ve bulgu sonucunu döndürür.

        Args:
            query:       "Kalp hastalığı sınıflandırması için uygun veri seti bul."
            db_path:     SQLite DB yolu (yoksa self.db_path kullanılır).
            constraints: Kullanıcı kısıtları (task_type, row/feature min/max, hedef,
                         license metni, require_license).
            sources:     ["openml", "uci"] alt kümesi (varsayılan: ikisi).
            search_only: True → indirme/kayıt yapılmaz; sıralı adaylar döner
                         (kullanıcı adayı arayüzden seçer).
            llm_budget:  Paylaşılan iş akışı bütçesinden araştırmaya ayrılan çağrı (≤4).
            require_target: True → kullanılabilir hedef sütunu olmayan aday atlanır
                         (analiz kullanıcıya sormadan başlayacaksa).
            user_target: Kullanıcının seçtiği hedef; adayın kendi hedefinin yerine geçer.

        Returns:
            ResearchResult — başarılı olursa dataset_id ve all_candidates içerir.
        """
        t0 = time.time()
        effective_db = db_path or self.db_path
        events: list[str] = []
        self._rejected = []
        self._last_assessments = []
        sources = [s for s in (sources or ["openml", "uci"]) if s in ("openml", "uci")] or ["openml", "uci"]

        provider_name = type(self.llm).__name__
        self._emit("research_started", f"Research Agent başladı: {query!r}",
                   {"query": query, "sources": sources, "constraints": constraints or {}})

        def _finish(result: ResearchResult) -> ResearchResult:
            result.original_query = query
            result.duration_seconds = round(time.time() - t0, 3)
            result.llm_calls_used = int(self.llm.session_provider_calls)
            result.rejected_candidates = list(self._rejected)
            result.candidate_assessments = list(self._last_assessments)
            if result.llm_provider_used is None:
                result.llm_provider_used = provider_name
            if result.status in ("success", "partial"):
                self._emit("research_completed",
                           f"Araştırma tamamlandı: {result.dataset_name} seçildi.",
                           {"dataset_id": result.dataset_id, "dataset_name": result.dataset_name})
            elif result.status == "candidates_found":
                self._emit("research_completed",
                           f"Aday listesi hazır ({len(result.all_candidates)} aday).", None)
            else:
                self._emit("research_failed" if result.status == "failed" else "no_suitable_dataset",
                           result.error or result.failure_reason or result.status,
                           {"status": result.status, "failure_reason": result.failure_reason})
            return result

        # 1. Niyet çıkarma (LLM bütçesi slot 1)
        events.append("Adım 1: LLM ile araştırma niyeti çıkarılıyor.")
        intent, llm_degraded = self._extract_intent(query, events, provider_name, budget=llm_budget)
        if intent is None:
            return _finish(ResearchResult(
                status="failed",
                events=events,
                llm_provider_used=provider_name,
                llm_intent_degraded=True,
                failure_reason=getattr(self.llm, "last_call_error_reason", None) or "intent_extraction_failed",
                error=(
                    f"LLM niyet çıkarma başarısız ({provider_name}"
                    f"{', ' + str(getattr(self.llm, 'last_call_error_reason', '')) if getattr(self.llm, 'last_call_error_reason', None) not in (None, 'none') else ''}). "
                    "LLM_FALLBACK_ENABLED=false — stub ikamesi yapılmadı. "
                    "Deterministik modu açıkça seçebilir veya kayıtlı bir veri setiyle devam edebilirsiniz."
                ),
            ))
        intent = self._apply_constraints(intent, constraints)
        intent_dict = intent.model_dump()
        self._emit("research_intent_extracted",
                   f"Niyet: {intent.task_type}, İngilizce arama terimleri: "
                   f"{', '.join(intent.topic_keywords or intent.keywords)}",
                   {"intent": intent_dict, "degraded": llm_degraded, "provider": provider_name})

        # 2. Kaynak araması
        events.append(
            f"Adım 2: OpenML ve UCI'da '{intent.task_type}' veri seti aranıyor "
            f"(anahtar kelimeler: {intent.topic_keywords or intent.keywords})."
        )
        source_errors: list[str] = []
        openml_candidates = self._search_source("openml", intent, events, source_errors) if "openml" in sources else []
        uci_candidates    = self._search_source("uci", intent, events, source_errors) if "uci" in sources else []
        all_candidates    = openml_candidates + uci_candidates
        source_counts = {"openml": len(openml_candidates), "uci": len(uci_candidates)}
        self._emit("dataset_candidates_found",
                   f"Aday bulundu: OpenML {len(openml_candidates)}, UCI {len(uci_candidates)}.",
                   {"source_counts": source_counts, "source_errors": source_errors})

        base = dict(
            llm_provider_used=provider_name, llm_intent_degraded=llm_degraded,
            intent=intent_dict, source_counts=source_counts, source_errors=source_errors,
        )

        if not all_candidates:
            provider_failure = len(source_errors) > 0
            return _finish(ResearchResult(
                status="failed" if provider_failure else "no_suitable_dataset",
                events=events,
                total_candidates_found=0,
                candidates_shown=0,
                failure_reason="catalog_unavailable" if provider_failure else "no_candidates",
                error=(
                    "Katalog araması başarısız: " + "; ".join(source_errors)
                    if provider_failure else "Hiçbir kaynaktan aday veri seti bulunamadı."
                ),
                **base,
            ))

        total_found = len(all_candidates)
        events.append(f"Toplam {total_found} aday bulundu (OpenML: {len(openml_candidates)}, UCI: {len(uci_candidates)}).")

        # 2b. Novel entity gate: tamamen hayali/bilinmeyen varlık için adaylarda eşleşme aranır
        if intent.is_novel_entity and intent.primary_entity:
            entity_lower = intent.primary_entity.lower()
            entity_found = any(
                entity_lower in c.name.lower() or entity_lower in (c.description or "").lower()
                for c in all_candidates
            )
            if not entity_found:
                events.append(
                    f"[GATE] Novel entity '{intent.primary_entity}' hiçbir adayda bulunamadı; "
                    "araştırma durduruldu."
                )
                for c in all_candidates[:10]:
                    self._reject(c, "entity_gate", f"'{intent.primary_entity}' varlığını içermiyor")
                return _finish(ResearchResult(
                    status="no_suitable_dataset",
                    events=events,
                    all_candidates=[],
                    total_candidates_found=total_found,
                    candidates_shown=0,
                    failure_reason=(
                        f"Novel entity '{intent.primary_entity}' found in no candidate dataset."
                    ),
                    error=(
                        f"Araştırılan varlık '{intent.primary_entity}' hiçbir veri setinde bulunamadı."
                    ),
                    **base,
                ))

        # 2c. Mandatory domain terms hard filter: zorunlu alan terimleri kontrol edilir
        if intent.mandatory_domain_terms:
            _mdt = [t.lower() for t in intent.mandatory_domain_terms]
            kept = []
            for c in all_candidates:
                if any(term in (c.name + " " + (c.description or "")).lower() for term in _mdt):
                    kept.append(c)
                else:
                    self._reject(c, "mandatory_terms", f"zorunlu terimlerden hiçbiri yok ({', '.join(_mdt[:3])})")
            removed = len(all_candidates) - len(kept)
            all_candidates = kept
            if removed > 0:
                events.append(
                    f"{removed} aday zorunlu alan terimi filtresiyle çıkarıldı "
                    f"(gerekli: {', '.join(_mdt[:3])!r})."
                )
            if not all_candidates:
                return _finish(ResearchResult(
                    status="no_suitable_dataset",
                    events=events,
                    all_candidates=[],
                    total_candidates_found=total_found,
                    candidates_shown=0,
                    failure_reason=f"No candidates passed mandatory domain terms filter: {_mdt}",
                    error="Hiçbir aday zorunlu alan terimlerini içermiyor.",
                    **base,
                ))
            total_found = len(all_candidates)

        # 2d. Bilinen metadata ile zorunlu kısıt filtresi (bilinmeyen = elenmez, indirmede doğrulanır)
        constrained = []
        for c in all_candidates:
            reason = self._metadata_constraint_violation(c, intent)
            if reason:
                self._reject(c, "constraints", reason)
            else:
                constrained.append(c)
        all_candidates = constrained
        if not all_candidates:
            return _finish(ResearchResult(
                status="no_suitable_dataset", events=events, all_candidates=[],
                total_candidates_found=total_found, candidates_shown=0,
                failure_reason="constraints_unsatisfied",
                error="Hiçbir aday zorunlu satır/özellik kısıtlarını sağlamıyor.",
                **base,
            ))

        # 3. Deterministik puanlama ve sıralama
        events.append("Adım 3: Adaylar deterministik olarak puanlanıyor.")
        ranked = rank_candidates(all_candidates, intent)
        diversified = _diversify_candidates(ranked)
        for c in ranked:
            if c not in diversified:
                self._reject(c, "diversity", "aynı veri seti ailesinin varyantı (çeşitlilik korunuyor)")
        ranked = diversified

        # 3a. Gösterilecek adayların lisans/hedef/boyut bilgisini tamamla ve kısıtları yeniden uygula
        ranked = self._enrich_shown(ranked, intent, constraints or {}, events)
        if not ranked:
            return _finish(ResearchResult(
                status="no_suitable_dataset", events=events, all_candidates=[],
                total_candidates_found=total_found, candidates_shown=0,
                failure_reason="constraints_unsatisfied",
                error="Hiçbir aday zorunlu kısıtları (boyut, görev türü, lisans) sağlamıyor.",
                **base,
            ))
        ranked = rank_candidates(ranked, intent)

        # 3b. LLM ikinci aşama sıralama — en iyi 5 aday (bütçe slot 2)
        if len(ranked) > 1:
            top5     = ranked[:5]
            rest     = ranked[5:]
            reranked = self._llm_rerank_candidates(top5, intent, events)
            # Sert alaka filtresi: LLM'in açıkça alakasız (<0.3) bulduğu adaylar elenir.
            low = {a["candidate_id"] for a in self._last_assessments
                   if a.get("relevance_score") is not None and a["relevance_score"] < 0.3}
            if low:
                kept = []
                for c in reranked:
                    if f"{c.source}_{c.source_id}" in low:
                        self._reject(c, "llm_relevance", "LLM alaka puanı < 0.30")
                    else:
                        kept.append(c)
                reranked = kept
            ranked   = reranked + rest
            if not ranked:
                return _finish(ResearchResult(
                    status="no_suitable_dataset", events=events, all_candidates=[],
                    total_candidates_found=total_found, candidates_shown=0,
                    failure_reason="llm_relevance_filter",
                    error="LLM değerlendirmesine göre hiçbir aday sorguyla ilgili değil.",
                    **base,
                ))

        # Otonom akış yalnızca birkaç aday indirir; hedefi bilinenler önce denenir (sıra korunur).
        if require_target and not user_target:
            ranked = sorted(ranked, key=lambda c: c.target_status == "unknown")

        shown_count = min(len(ranked), _SHOWN_CANDIDATES)
        candidate_summary = ", ".join(
            f"{c.name}[{c.source}](puan={c.score:.2f})"
            for c in ranked[:shown_count]
        )
        events.append(f"Sıralı adaylar ({shown_count}/{total_found}): {candidate_summary}")
        self._emit("candidates_ranked", f"{shown_count} aday sıralandı.",
                   {"top": [{"name": c.name, "source": c.source, "source_id": c.source_id,
                             "score": c.score, "rows": c.row_count, "features": c.feature_count}
                            for c in ranked[:shown_count]],
                    "llm_assessments": self._last_assessments})

        if search_only:
            return _finish(ResearchResult(
                status="candidates_found", events=events, all_candidates=ranked[:20],
                total_candidates_found=total_found, candidates_shown=shown_count,
                **base,
            ))

        # 4. İndirme — üst 5 adayı dene, ilk başarılı anlamsal doğrulamadan geçende dur
        events.append("Adım 4: En iyi aday indirilip doğrulanıyor.")
        download_errors = 0
        for candidate in ranked[:5]:
            self._emit("dataset_selected",
                       f"Aday seçildi ve doğrulanacak: {candidate.name} ({candidate.source}:{candidate.source_id}).",
                       {"name": candidate.name, "source": candidate.source,
                        "source_id": candidate.source_id, "score": candidate.score,
                        "rationale": self._candidate_rationale(candidate)})
            before = len(self._rejected)
            result = self._try_download_and_register(
                candidate, intent, effective_db, events,
                require_target=require_target, user_target=user_target,
            )
            if result is not None:
                result.all_candidates         = ranked
                result.total_candidates_found = total_found
                result.candidates_shown       = shown_count
                result.llm_provider_used      = provider_name
                result.llm_intent_degraded    = llm_degraded
                result.intent                 = intent_dict
                result.source_counts          = source_counts
                result.source_errors          = source_errors
                result.selection_rationale    = self._candidate_rationale(candidate)
                return _finish(result)
            if any(r.get("stage") == "download" for r in self._rejected[before:]):
                download_errors += 1

        all_download_errors = download_errors == len(ranked[:5])
        return _finish(ResearchResult(
            status="failed" if all_download_errors else "no_suitable_dataset",
            events=events,
            all_candidates=ranked,
            total_candidates_found=total_found,
            candidates_shown=shown_count,
            failure_reason="download_failed" if all_download_errors else "validation_rejected_all",
            error=(
                "Sıralı adayların hiçbiri indirilemedi."
                if all_download_errors else
                "Sıralı adayların hiçbiri doğrulamadan geçemedi (konu, hedef, görev türü veya kısıtlar); "
                "alakasız veri seti kaydedilmedi."
                + (" Aday listesinden bir veri seti seçip hedef sütunu kendiniz belirleyebilirsiniz."
                   if require_target else "")
            ),
            **base,
        ))

    def register_candidate(
        self,
        source: str,
        source_id: str,
        db_path: Optional[str] = None,
        *,
        name: Optional[str] = None,
        intent: Optional[dict] = None,
    ) -> ResearchResult:
        """
        Kullanıcının arayüzde seçtiği adayı indirir ve kaydeder.

        Manuel seçim güvenlik ve yapısal doğrulamayı ATLAMAZ: indirme
        izin listesindeki sağlayıcılarla yapılır, CSV boyut/satır/sütun
        doğrulaması, hedef/görev uyumluluğu ve zorunlu satır kısıtları
        uygulanır. Konu (anlamsal) eşleşmesi kullanıcı seçimi olduğu için
        reddetme yerine uyarı olarak raporlanır.
        """
        t0 = time.time()
        self._rejected = []
        events: list[str] = [f"Manuel seçim: {source}:{source_id}"]
        if source not in ("openml", "uci") or not str(source_id).strip():
            return ResearchResult(status="failed", events=events, error="Geçersiz kaynak veya kimlik.")
        if source == "openml" and not str(source_id).isdigit():
            return ResearchResult(status="failed", events=events, error="OpenML kimliği sayısal olmalıdır.")
        parsed_intent = None
        if intent:
            try:
                parsed_intent = ResearchIntent(**intent)
            except Exception:
                parsed_intent = None
        if parsed_intent is None:
            parsed_intent = ResearchIntent(task_type="classification", keywords=["manual"], topic_keywords=[])
            check_task = False
        else:
            check_task = True
        candidate = DatasetCandidate(name=name or f"{source}_{source_id}", source=source, source_id=str(source_id))
        result = self._try_download_and_register(
            candidate, parsed_intent, db_path or self.db_path, events,
            semantic_mode="warn", check_task_type=check_task,
        )
        if result is None:
            return ResearchResult(
                status="failed", events=events, rejected_candidates=list(self._rejected),
                error="Seçilen aday indirilemedi veya doğrulamadan geçemedi: "
                      + "; ".join(r["reason"] for r in self._rejected),
                duration_seconds=round(time.time() - t0, 3),
            )
        result.selection_rationale = "Kullanıcı tarafından manuel seçildi."
        result.duration_seconds = round(time.time() - t0, 3)
        result.intent = parsed_intent.model_dump() if check_task else None
        return result

    def _enrich_shown(
        self,
        ranked: list[DatasetCandidate],
        intent: ResearchIntent,
        constraints: dict,
        events: list[str],
    ) -> list[DatasetCandidate]:
        """
        En iyi adayları kaynak metadata'sıyla tamamlar; kısıta takılanın yerine sıradakini alır.

        En fazla _SHOWN_CANDIDATES aday döner ve en fazla _MAX_METADATA_LOOKUPS istek yapılır.
        """
        kept: list[DatasetCandidate] = []
        pool = ranked[:_MAX_METADATA_LOOKUPS]
        looked_up = 0
        with ThreadPoolExecutor(max_workers=_METADATA_WORKERS) as executor:
            while looked_up < len(pool) and len(kept) < _SHOWN_CANDIDATES:
                batch = pool[looked_up:looked_up + _SHOWN_CANDIDATES - len(kept)]
                looked_up += len(batch)
                for c in executor.map(enrich_candidate, batch):
                    reason = (self._metadata_constraint_violation(c, intent)
                              or self._license_violation(c, constraints))
                    if reason:
                        self._reject(c, "constraints", reason)
                    else:
                        kept.append(c)
        missing = sum(c.metadata_status == "unavailable" for c in kept)
        events.append(
            f"{looked_up} aday için kaynak metadata'sı sorgulandı; {len(kept)} aday listelendi"
            + (f" ({missing} adayın metadata'sı alınamadı)." if missing else ".")
        )
        return kept

    @staticmethod
    def _license_violation(c: DatasetCandidate, constraints: dict) -> Optional[str]:
        """İsteğe bağlı lisans filtresi: `license` (metin içerir) ve `require_license`."""
        wanted = str(constraints.get("license") or "").strip()
        if not c.license and (wanted or constraints.get("require_license")):
            return "lisans bilgisi bilinmiyor"
        if wanted and wanted.lower() not in c.license.lower():
            return f"lisans '{c.license}' istenen '{wanted}' ile uyuşmuyor"
        return None

    @staticmethod
    def _metadata_constraint_violation(c: DatasetCandidate, intent: ResearchIntent) -> Optional[str]:
        if c.row_count is not None:
            if c.row_count > MAX_ROWS:
                return f"{c.row_count} satır > sistem sınırı {MAX_ROWS}"
            if intent.row_count_min and c.row_count < intent.row_count_min:
                return f"{c.row_count} satır < zorunlu min {intent.row_count_min}"
            if intent.row_count_max and c.row_count > intent.row_count_max:
                return f"{c.row_count} satır > zorunlu max {intent.row_count_max}"
        if c.feature_count is not None:
            if intent.feature_count_min and c.feature_count < intent.feature_count_min:
                return f"{c.feature_count} özellik < zorunlu min {intent.feature_count_min}"
            if intent.feature_count_max and c.feature_count > intent.feature_count_max:
                return f"{c.feature_count} özellik > zorunlu max {intent.feature_count_max}"
        if c.reported_task_type and c.reported_task_type != intent.task_type:
            return f"bildirilen görev türü {c.reported_task_type} ≠ istenen {intent.task_type}"
        return None

    def _candidate_rationale(self, candidate: DatasetCandidate) -> str:
        cid = f"{candidate.source}_{candidate.source_id}"
        llm = next((a for a in self._last_assessments if a.get("candidate_id") == cid), None)
        text = f"Deterministik puan {candidate.score:.2f}"
        if llm:
            text += f"; LLM alaka puanı {llm.get('relevance_score')}"
            if llm.get("reasoning"):
                text += f" — {llm['reasoning']}"
        return text

    # ----------------------------------------------------------------
    # Özel yardımcı metotlar
    # ----------------------------------------------------------------

    def _extract_intent(
        self,
        query: str,
        events: list[str],
        provider_name: str,
        budget: int = _LLM_BUDGET_RESEARCH,
    ) -> tuple[Optional[ResearchIntent], bool]:
        """
        LLM'den niyet çıkarır.

        Returns:
            (intent, degraded) — degraded=True ise stub fallback kullanıldı.
            intent=None ise fallback izni yok veya stub da başarısız oldu.
        """
        is_stub = isinstance(self.llm, StubLLMClient)

        self.llm.begin_session(max(0, min(int(budget), _LLM_BUDGET_RESEARCH)))
        raw = self.llm.extract_research_intent(query)

        if raw is not None:
            intent = self._parse_intent(raw, events)
            if intent is not None:
                events.append(
                    f"Niyet çıkarıldı ({provider_name}): "
                    f"task_type={intent.task_type}, "
                    f"keywords={intent.topic_keywords or intent.keywords}"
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
        errors: Optional[list[str]] = None,
    ) -> list[DatasetCandidate]:
        errors = errors if errors is not None else []
        before = len(errors)
        try:
            search = search_openml if source == "openml" else search_uci
            found = search(intent, errors=errors)
        except Exception as exc:
            logger.warning("%s arama hatası: %s", source, exc, exc_info=True)
            errors.append(f"{source}: arama başarısız oldu")
            found = []
        events.extend(f"{source.upper()} arama hatası: {e}" for e in errors[before:])
        return found

    def _llm_rerank_candidates(
        self,
        candidates: list[DatasetCandidate],
        intent: ResearchIntent,
        events: list[str],
    ) -> list[DatasetCandidate]:
        """
        LLM ile en iyi 5 adayı yeniden sıralar (ikinci aşama).

        LLM bütçesi yoksa veya stub kullanılıyorsa orijinal sıra korunur.
        LLM hayali aday ID'si üretirse o değerlendirme atlanır.
        """
        candidates_data = [
            {
                "id": f"{c.source}_{c.source_id}",
                "name": c.name,
                "source": c.source,
                "description": c.description or "",
                "row_count": c.row_count,
                "feature_count": c.feature_count,
                "task_type": c.reported_task_type or "unknown",
            }
            for c in candidates
        ]
        intent_data = {
            "task_type":               intent.task_type,
            "topic_keywords":          intent.topic_keywords or intent.keywords,
            "synonyms":                intent.synonyms,
            "expected_target_variable": intent.expected_target_variable,
        }

        try:
            raw = self.llm.evaluate_candidates(
                json.dumps(candidates_data, ensure_ascii=False),
                json.dumps(intent_data, ensure_ascii=False),
            )
        except Exception as exc:
            events.append(f"LLM aday değerlendirmesi beklenmeyen hata: {exc}")
            return candidates

        if raw is None:
            if self.llm.budget_exhausted:
                _skip_reason = "bütçe tükendi"
            else:
                _err = getattr(self.llm, 'last_call_error_reason', None)
                if _err and _err != "none":
                    _skip_reason = _err
                elif isinstance(self.llm, StubLLMClient):
                    _skip_reason = "stub"
                else:
                    _skip_reason = "bilinmeyen hata"
            events.append(f"LLM aday değerlendirmesi atlandı ({_skip_reason}).")
            self._emit("llm_rerank_skipped",
                       f"LLM aday değerlendirmesi atlandı ({_skip_reason}); deterministik sıra kullanılıyor.",
                       {"reason": _skip_reason})
            return candidates

        try:
            result      = json.loads(raw.strip())
            evaluations = result.get("evaluations", [])
        except Exception:
            events.append("LLM aday değerlendirmesi JSON ayrıştırılamadı; deterministik sıra kullanılıyor.")
            return candidates

        # Gerçek aday haritası — hayali ID koruması
        id_map: dict[str, DatasetCandidate] = {
            f"{c.source}_{c.source_id}": c for c in candidates
        }
        scored: list[tuple[float, DatasetCandidate]] = []

        for ev in evaluations:
            cid = str(ev.get("candidate_id", ""))
            if cid not in id_map:
                events.append(f"[UYARI] LLM hayali aday ID döndürdü: {cid!r}. Atlanıyor.")
                continue
            try:
                rel_score = max(0.0, min(1.0, float(ev.get("relevance_score", 0.0))))
            except (TypeError, ValueError):
                events.append(f"[UYARI] LLM geçersiz alaka puanı döndürdü: {cid!r}.")
                continue
            scored.append((rel_score, id_map[cid]))
            self._last_assessments.append({
                "candidate_id": cid,
                "name": id_map[cid].name,
                "relevance_score": rel_score,
                "task_compatible": ev.get("task_compatible"),
                "target_compatible": ev.get("target_compatible"),
                "recommended": bool(ev.get("recommended", False)),
                "reasoning": str(ev.get("reasoning", ""))[:300],
            })

        if not scored:
            events.append("LLM sıralama sonucu boş; deterministik sıra korunuyor.")
            return candidates

        scored.sort(key=lambda x: x[0], reverse=True)
        reranked = [c for _, c in scored]

        # LLM tarafından değerlendirilmeyen adaylar sona eklenir
        mentioned = {f"{c.source}_{c.source_id}" for c in reranked}
        remaining = [c for c in candidates if f"{c.source}_{c.source_id}" not in mentioned]

        top_name = reranked[0].name if reranked else "unknown"
        events.append(f"LLM yeniden sıraladı: en iyi aday = {top_name!r}")
        return reranked + remaining

    def _semantic_validate(
        self,
        candidate: DatasetCandidate,
        intent: ResearchIntent,
        df: pd.DataFrame,
    ) -> tuple[bool, str]:
        """
        İndirilen veri setinin kullanıcı konusuyla ilgili olup olmadığını kontrol eder.

        Veri seti adı VEYA sütun isimlerinden herhangi biri konu anahtar kelimelerini
        içermelidir. Hiçbiri içermiyorsa veri seti reddedilir.
        """
        topic_kws = intent.topic_keywords or intent.keywords
        synonyms  = intent.synonyms or []
        all_terms = [k.lower() for k in (topic_kws + synonyms)]

        if not all_terms:
            return True, "konu anahtar kelimesi yok — doğrulama atlandı"

        name_text = candidate.name.lower()
        col_text  = " ".join(str(c).lower() for c in df.columns)
        combined  = name_text + " " + col_text

        hits = sum(1 for kw in all_terms if kw in combined)
        if hits == 0:
            return False, (
                f"Hiçbir konu anahtar kelimesi ({', '.join(all_terms[:4])!r}) "
                f"veri seti adında veya sütun isimlerinde bulunamadı. "
                f"Sütunlar: {list(df.columns[:8])}"
            )

        return True, "OK"

    def _try_download_and_register(
        self,
        candidate: DatasetCandidate,
        intent: ResearchIntent,
        db_path: Optional[str],
        events: list[str],
        *,
        semantic_mode: str = "reject",
        check_task_type: bool = True,
        require_target: bool = False,
        user_target: Optional[str] = None,
    ) -> Optional[ResearchResult]:
        """
        Tek bir adayı indirir, yapısal+anlamsal doğrular ve kaydeder.

        Doğrulama adımları (hepsi gerçek indirilen dosya üzerinde):
          1. Güvenli indirme (izin listeli sağlayıcı, boyut sınırı).
          2. Uyumsuz hedef kalıbı (ör. diyabet teşhisi için 'readmitted').
          3. CSV yapısı (boyut ≤50MB, 10–50.000 satır, ≥2 sütun).
          4. Zorunlu satır/özellik kısıtları (gerçek sayılar).
          5. Hedef sütunun varlığı ve görev türüyle uyumu.
          6. Anlamsal konu doğrulaması (ad + sütun adları).

        Returns:
            ResearchResult (başarılı) veya None (bu aday başarısız, sonrakini dene).
        """
        events.append(f"İndirme deneniyor: {candidate.name} (kaynak={candidate.source}, id={candidate.source_id})")
        validation: dict = {"download": None, "target_pattern": None, "structure": None,
                            "constraints": None, "target_task": None, "semantic": None}

        try:
            if candidate.source == "openml":
                file_path, file_hash, suggested_target = download_openml_dataset(
                    candidate, self.storage_dir
                )
            else:
                file_path, file_hash, suggested_target = download_uci_dataset(
                    candidate, self.storage_dir
                )
        except ValidationError as exc:
            events.append(f"CSV doğrulama hatası ({candidate.name}): {exc}")
            self._reject(candidate, "structure", f"CSV doğrulama: {exc}")
            return None
        except Exception as exc:
            # DownloadError metinleri kullanıcıya gösterilebilir; diğerleri yalnızca loglanır.
            reason = str(exc) if isinstance(exc, DownloadError) else "veri seti indirilemedi veya dönüştürülemedi"
            logger.warning("İndirme hatası (%s:%s): %s", candidate.source, candidate.source_id, exc)
            events.append(f"İndirme hatası ({candidate.name}): {reason}")
            self._reject(candidate, "download", f"indirme hatası: {reason}")
            return None
        validation["download"] = "ok"
        self._emit("dataset_downloaded",
                   f"İndirildi: {candidate.name} → {os.path.basename(file_path)} (sha256 {file_hash[:12]}…).",
                   {"name": candidate.name, "file": os.path.basename(file_path), "sha256": file_hash[:16]})

        # Paylaşılan kayda yalnızca kaynağın hedefi yazılır; kullanıcının seçimi kendine özeldir.
        source_target = suggested_target
        if user_target:
            suggested_target = user_target

        # Uyumsuz hedef değişken kontrolü (CSV yüklenmeden önce)
        if suggested_target and not user_target and intent.incompatible_targets:
            target_lower = suggested_target.lower()
            for bad_pattern in intent.incompatible_targets:
                if bad_pattern.lower() in target_lower:
                    events.append(
                        f"[UYARI] {candidate.name}: hedef '{suggested_target}' "
                        f"uyumsuz kalıp içeriyor ('{bad_pattern}'). Sonraki aday deneniyor."
                    )
                    self._reject(candidate, "target_semantics",
                                 f"hedef '{suggested_target}' tahmin amacıyla uyumsuz ('{bad_pattern}')")
                    return None
        validation["target_pattern"] = "ok"

        try:
            df = validate_csv(file_path)
        except ValidationError as exc:
            events.append(f"CSV doğrulama hatası ({candidate.name}): {exc}")
            self._reject(candidate, "structure", f"CSV doğrulama: {exc}")
            return None
        validation["structure"] = "ok"

        # Satır sayısı kısıtlaması kontrolü (gerçek satır sayısı CSV'den okunur)
        actual_rows = len(df)
        actual_features = len(df.columns) - 1
        violation = None
        if intent.row_count_min and actual_rows < intent.row_count_min:
            violation = f"{actual_rows} satır < zorunlu min {intent.row_count_min}"
        elif intent.row_count_max and actual_rows > intent.row_count_max:
            violation = f"{actual_rows} satır > zorunlu max {intent.row_count_max}"
        elif intent.feature_count_min and actual_features < intent.feature_count_min:
            violation = f"{actual_features} özellik < zorunlu min {intent.feature_count_min}"
        elif intent.feature_count_max and actual_features > intent.feature_count_max:
            violation = f"{actual_features} özellik > zorunlu max {intent.feature_count_max}"
        if violation:
            events.append(f"[UYARI] {candidate.name}: {violation}. Sonraki aday deneniyor.")
            self._reject(candidate, "constraints", violation)
            return None
        validation["constraints"] = "ok"

        # Hedef sütun: sağlayıcı varsayılanı; yoksa niyetteki beklenen hedef sütun adı.
        if not suggested_target and intent.expected_target_variable in df.columns:
            suggested_target = intent.expected_target_variable
        if suggested_target and suggested_target in df.columns and check_task_type:
            try:
                from src.agents.analysis_agent import AnalysisAgent, AnalysisError
                AnalysisAgent().resolve_task_type(df, suggested_target, intent.task_type)
            except AnalysisError as exc:
                events.append(f"[UYARI] {candidate.name}: hedef/görev uyumsuz: {exc}")
                self._reject(candidate, "target_task", f"hedef/görev uyumsuz: {exc}")
                return None
            validation["target_task"] = "ok"
        elif not suggested_target or suggested_target not in df.columns:
            if require_target:
                reason = (f"hedef sütun '{suggested_target}' veri setinde yok" if suggested_target
                          else "hedef sütun bilinmiyor")
                events.append(f"[UYARI] {candidate.name}: {reason}. Sonraki aday deneniyor.")
                self._reject(candidate, "target_task", reason)
                return None
            validation["target_task"] = "unknown_target"

        # Anlamsal doğrulama: konuyla ilgisi olmayan veri seti reddedilir.
        valid, reason = self._semantic_validate(candidate, intent, df)
        if not valid:
            if semantic_mode == "reject":
                events.append(
                    f"[UYARI] Anlamsal doğrulama başarısız ({candidate.name}): {reason}. "
                    "Sonraki aday deneniyor."
                )
                self._reject(candidate, "semantic", reason)
                return None
            validation["semantic"] = f"warning: {reason}"
        else:
            validation["semantic"] = "ok" if reason == "OK" else reason

        events.append(
            f"Doğrulama başarılı: {len(df)} satır, {len(df.columns)} sütun, "
            f"sha256={file_hash[:12]}..."
        )
        self._emit("dataset_validated",
                   f"Doğrulandı: {candidate.name} — {len(df)} satır, {len(df.columns)} sütun, hedef={suggested_target}.",
                   {"name": candidate.name, "rows": len(df), "columns": len(df.columns),
                    "target": suggested_target, "validation": validation})

        # Lisans yalnızca sağlayıcıdan alınır (manuel seçimde istemcinin gönderdiğine güvenilmez).
        if candidate.metadata_status != "fetched":
            described = enrich_candidate(candidate)
            candidate = candidate.model_copy(update={
                "license": described.license, "license_source": described.license_source})
        license_info = {
            "license": candidate.license, "license_status": candidate.license_status,
            "license_source": candidate.license_source if candidate.license else None,
            "source_url": candidate.source_url,
        }
        events.append(f"Lisans: {candidate.license or 'bilinmiyor / doğrulanmadı'}")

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
                **license_info,
                suggested_target=suggested_target,
                events=events,
                validation=validation,
            )

        try:
            conn = init_db(db_path)
            try:
                already_registered = find_dataset_by_hash(conn, file_hash) is not None
                dataset_id = register_dataset(
                    conn, candidate, file_path, file_hash, df,
                    suggested_target=source_target if user_target else suggested_target,
                    storage_dir=self.storage_dir,
                )
            finally:
                conn.close()
        except Exception as exc:
            logger.error("Veri seti kayıt hatası (%s): %s", candidate.name, exc, exc_info=True)
            events.append(f"Veritabanı kayıt hatası ({candidate.name}).")
            self._reject(candidate, "registration", "veri seti veritabanına kaydedilemedi")
            return None

        message = (
            f"Bu veri seti daha önce kaydedilmiş (aynı SHA-256); mevcut kayıt kullanılıyor: dataset_id={dataset_id}"
            if already_registered else f"Veri seti kaydedildi: dataset_id={dataset_id}"
        )
        events.append(message)
        self._emit("dataset_registered", message + ".",
                   {"dataset_id": dataset_id, "name": candidate.name,
                    "already_registered": already_registered})
        return ResearchResult(
            status="success",
            dataset_id=dataset_id,
            dataset_name=candidate.name,
            source=candidate.source,
            source_dataset_id=candidate.source_id,
            file_path=file_path,
            row_count=len(df),
            column_count=len(df.columns),
            **license_info,
            suggested_target=suggested_target,
            already_registered=already_registered,
            events=events,
            validation=validation,
        )

    # Sembolik bağlantı koruması için yasaklı sistem kökleri
    _FORBIDDEN_STORAGE_ROOTS = (
        "/etc", "/bin", "/usr", "/sys", "/proc", "/root",
        "/private/etc", "/private/bin",
    )

    @staticmethod
    def _safe_storage_dir(storage_dir: str) -> str:
        """
        Path traversal ve sembolik bağlantı koruması.

        ".." içeren yollar reddedilir. Mutlak yollarda sembolik bağlantılar
        çözülerek sistem dizinlerine kaçış engellenir.
        """
        norm_parts = os.path.normpath(storage_dir).split(os.sep)
        if ".." in norm_parts:
            raise ValueError(
                f"storage_dir güvenli değil — '..' içeriyor: {storage_dir!r}"
            )
        if os.path.isabs(storage_dir) and os.path.exists(storage_dir):
            resolved = os.path.realpath(storage_dir)
            forbidden = ResearchAgent._FORBIDDEN_STORAGE_ROOTS
            if any(resolved == p or resolved.startswith(p + os.sep) for p in forbidden):
                raise ValueError(
                    f"storage_dir güvenli değil — sembolik bağlantı veya yol "
                    f"sistem dizinine yönlendiriyor: {storage_dir!r} -> {resolved!r}"
                )
        return storage_dir
