"""
FR-02 / FR-03 — Araştırma ajanı API endpoint'i.

POST /research/find
  Kullanıcı doğal dil sorgusunu alır, uygun veri setini keşfeder,
  indirir, doğrular ve dataset_id ile birlikte meta veri döndürür.
  Kimlik doğrulaması zorunludur (Bearer token).
POST /research/search
  Yalnızca arama: niyet + sıralı adaylar + reddedilen adaylar (indirme yok).
POST /research/register
  Kullanıcının seçtiği adayı güvenli indirir, doğrular ve kaydeder.
"""

from __future__ import annotations

import logging
import os
import sqlite3
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

import src.config as config
from src.agents.research_agent import ResearchAgent
from src.api.dependencies import get_current_user, get_db
from src.api.licensing import LicenseInfo
from src.api.params import ResearchConstraints
from src.datasets.access import grant_dataset_access

logger = logging.getLogger(__name__)

_APPROVED_STORAGE_ROOT = "data/research"
_AGENT_ERROR = "Araştırma sırasında beklenmeyen bir hata oluştu; ayrıntılar sunucu günlüğüne yazıldı."


def _validate_storage_dir(storage_dir: str) -> str:
    """
    API katmanı güvenlik: Sadece onaylanmış kök altındaki göreceli yollara izin ver.

    Mutlak yollar, ".." içeren yollar ve onaylanmış kökün dışındakiler
    varsayılan dizine yönlendirilir.
    """
    if not storage_dir or not storage_dir.strip():
        return _APPROVED_STORAGE_ROOT
    if os.path.isabs(storage_dir):
        logger.warning("API: mutlak storage_dir reddedildi, varsayılana dönülüyor: %s", storage_dir)
        return _APPROVED_STORAGE_ROOT
    normalized = os.path.normpath(storage_dir)
    if ".." in normalized.split(os.sep):
        logger.warning("API: güvensiz storage_dir reddedildi: %s", storage_dir)
        return _APPROVED_STORAGE_ROOT
    if normalized != _APPROVED_STORAGE_ROOT and not normalized.startswith(
        _APPROVED_STORAGE_ROOT + os.sep
    ):
        logger.warning(
            "API: storage_dir onaylanmış kök dışında, varsayılana dönülüyor: %s", storage_dir
        )
        return _APPROVED_STORAGE_ROOT
    return storage_dir

router = APIRouter(prefix="/research", tags=["research"])


# ---------------------------------------------------------------------------
# Pydantic modelleri
# ---------------------------------------------------------------------------

class ResearchRequest(BaseModel):
    query: str
    storage_dir: str = "data/research"
    constraints: Optional[ResearchConstraints] = None
    sources: Optional[list[Literal["openml", "uci"]]] = None
    llm_mode: Literal["auto", "deterministic"] = "auto"


class RegisterCandidateRequest(BaseModel):
    source: Literal["openml", "uci"]
    source_id: str
    name: Optional[str] = None
    intent: Optional[dict] = None


class ResearchResponse(LicenseInfo):
    status:                    str
    dataset_id:                Optional[int]   = None
    dataset_name:              Optional[str]   = None
    source:                    Optional[str]   = None
    source_dataset_id:         Optional[str]   = None
    row_count:                 Optional[int]   = None
    column_count:              Optional[int]   = None
    suggested_target:          Optional[str]   = None
    already_registered:        bool            = False
    events:                    list[str]       = []
    error:                     Optional[str]   = None
    total_candidates_found:    Optional[int]   = None
    candidates_shown:          Optional[int]   = None
    llm_provider_used:         Optional[str]   = None
    llm_intent_degraded:       bool            = False
    failure_reason:            Optional[str]   = None
    llm_rerank_failure_reason: Optional[str]   = None
    original_query:            Optional[str]   = None
    intent:                    Optional[dict]  = None
    candidates:                list[dict]      = []
    rejected_candidates:       list[dict]      = []
    candidate_assessments:     list[dict]      = []
    selection_rationale:       Optional[str]   = None
    validation:                Optional[dict]  = None
    source_counts:             dict            = {}
    source_errors:             list[str]       = []
    llm_calls_used:            int             = 0
    duration_seconds:          Optional[float] = None
    llm_mode:                  Optional[str]   = None


def _constraints(request: ResearchRequest) -> Optional[dict]:
    return request.constraints.to_dict() if request.constraints else None


def _to_response(result, llm_mode: str) -> "ResearchResponse":
    data = result.model_dump()
    candidates = [c.model_dump() if hasattr(c, "model_dump") else c for c in result.all_candidates[:20]]
    data.pop("all_candidates", None)
    data.pop("file_path", None)  # sunucu dosya yolu istemciye verilmez
    return ResearchResponse(**data, candidates=candidates, llm_mode=llm_mode)


def _make_agent(llm_mode: str, storage_dir: str) -> ResearchAgent:
    from src.llm_client import LLMConfigurationError
    from src.workflow.runner import build_llm_client
    try:
        llm = build_llm_client(llm_mode)
    except LLMConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"LLM yapılandırma hatası: {exc}. Deterministik mod seçilebilir.",
        )
    return ResearchAgent(llm_client=llm, storage_dir=storage_dir, db_path=config.DB_PATH)


def _research_dir() -> str:
    return os.getenv("RESEARCH_STORAGE_DIR", _APPROVED_STORAGE_ROOT)


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

@router.post("/find", response_model=ResearchResponse, status_code=status.HTTP_200_OK)
def find_dataset(
    request:      ResearchRequest,
    current_user: dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """
    Doğal dil sorgusuna göre uygun veri seti keşfeder.

    - `query`      : "Kalp hastalığı sınıflandırması için uygun veri seti bul."
    - `storage_dir`: İndirilen dosyaların depolanacağı dizin (varsayılan: data/research).

    Başarılı olursa `dataset_id` ile `GET /datasets/{dataset_id}` sorgulanabilir.
    Başarısız olursa `status: "failed"` ve `error` alanında açıklama döner.
    """
    if not request.query or not request.query.strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="query alanı boş olamaz.",
        )

    safe_dir = _validate_storage_dir(request.storage_dir)
    if safe_dir == _APPROVED_STORAGE_ROOT:
        safe_dir = _research_dir()
    agent = _make_agent(request.llm_mode, safe_dir)
    try:
        result = agent.research(
            query=request.query, constraints=_constraints(request), sources=request.sources,
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Araştırma ajanı beklenmeyen hata: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=_AGENT_ERROR,
        )

    if result.dataset_id:
        grant_dataset_access(conn, current_user["id"], result.dataset_id, result.dataset_name)
    return _to_response(result, request.llm_mode)


@router.post("/search", response_model=ResearchResponse)
def search_candidates(
    request:      ResearchRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Research Agent'ı yalnızca arama modunda çalıştırır: niyet çıkarma,
    OpenML/UCI arama, filtreleme, deterministik + LLM sıralama.
    Hiçbir dosya indirilmez veya kaydedilmez; kullanıcı adayı seçer.
    """
    if not request.query or len(request.query.strip()) < 3:
        raise HTTPException(status_code=422, detail="query alanı boş olamaz.")
    agent = _make_agent(request.llm_mode, _research_dir())
    try:
        result = agent.research(
            query=request.query.strip(), constraints=_constraints(request),
            sources=request.sources, search_only=True,
        )
    except Exception as exc:
        logger.error("Araştırma araması hatası: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail=_AGENT_ERROR)
    return _to_response(result, request.llm_mode)


@router.post("/register", response_model=ResearchResponse)
def register_candidate(
    request:      RegisterCandidateRequest,
    current_user: dict = Depends(get_current_user),
    conn: sqlite3.Connection = Depends(get_db),
):
    """
    Kullanıcının seçtiği adayı izin listeli sağlayıcıdan güvenli biçimde
    indirir; yapısal doğrulama, hedef/görev uyumu ve kısıtlar uygulanır,
    ardından kaydedilir. Manuel seçim doğrulamayı ATLAMAZ.
    """
    from src.llm_client import StubLLMClient
    agent = ResearchAgent(llm_client=StubLLMClient(), storage_dir=_research_dir(), db_path=config.DB_PATH)
    result = agent.register_candidate(
        request.source, request.source_id, config.DB_PATH,
        name=request.name, intent=request.intent,
    )
    if result.dataset_id:
        grant_dataset_access(conn, current_user["id"], result.dataset_id, result.dataset_name)
    return _to_response(result, "manual")
