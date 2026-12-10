"""
FR-02 / FR-03 — Araştırma ajanı API endpoint'i.

POST /research/find
  Kullanıcı doğal dil sorgusunu alır, uygun veri setini keşfeder,
  indirir, doğrular ve dataset_id ile birlikte meta veri döndürür.
  Kimlik doğrulaması zorunludur (Bearer token).
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

import src.config as config
from src.agents.research_agent import ResearchAgent
from src.api.dependencies import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/research", tags=["research"])


# ---------------------------------------------------------------------------
# Pydantic modelleri
# ---------------------------------------------------------------------------

class ResearchRequest(BaseModel):
    query: str
    storage_dir: str = "data/research"


class ResearchResponse(BaseModel):
    status:                 str
    dataset_id:             Optional[int]   = None
    dataset_name:           Optional[str]   = None
    source:                 Optional[str]   = None
    source_dataset_id:      Optional[str]   = None
    file_path:              Optional[str]   = None
    row_count:              Optional[int]   = None
    column_count:           Optional[int]   = None
    suggested_target:       Optional[str]   = None
    events:                 list[str]       = []
    error:                  Optional[str]   = None
    total_candidates_found: Optional[int]   = None
    candidates_shown:       Optional[int]   = None
    llm_provider_used:      Optional[str]   = None
    llm_intent_degraded:    bool            = False


# ---------------------------------------------------------------------------
# Endpoint
# ---------------------------------------------------------------------------

@router.post("/find", response_model=ResearchResponse, status_code=status.HTTP_200_OK)
def find_dataset(
    request:      ResearchRequest,
    current_user: dict = Depends(get_current_user),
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

    try:
        agent  = ResearchAgent(storage_dir=request.storage_dir, db_path=config.DB_PATH)
        result = agent.research(query=request.query)
    except Exception as exc:
        logger.error("Araştırma ajanı beklenmeyen hata: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Araştırma ajanı hatası: {exc}",
        )

    return ResearchResponse(
        status=result.status,
        dataset_id=result.dataset_id,
        dataset_name=result.dataset_name,
        source=result.source,
        source_dataset_id=result.source_dataset_id,
        file_path=result.file_path,
        row_count=result.row_count,
        column_count=result.column_count,
        suggested_target=result.suggested_target,
        events=result.events,
        error=result.error,
        total_candidates_found=result.total_candidates_found,
        candidates_shown=result.candidates_shown,
        llm_provider_used=result.llm_provider_used,
        llm_intent_degraded=result.llm_intent_degraded,
    )
