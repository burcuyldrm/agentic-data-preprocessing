"""
Araştırma ajanı Pydantic şemaları.

ResearchIntent  : LLM'den çıkarılan yapılandırılmış arama niyeti.
DatasetCandidate: OpenML / UCI'dan dönen tek aday veri seti kaydı.
ResearchResult  : Araştırma çalıştırmasının nihai sonucu.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, computed_field


class ResearchIntent(BaseModel):
    """LLM'den çıkarılan yapılandırılmış araştırma niyeti."""

    task_type: Literal["classification", "regression"]
    keywords: list[str] = Field(min_length=1, max_length=8)
    domain: Optional[str] = None
    # Sadece alan özgü anahtar kelimeler — sınıflandırma/regresyon gibi ML terimleri içermez.
    topic_keywords: Optional[list[str]] = None
    synonyms: Optional[list[str]] = None
    expected_target_variable: Optional[str] = None
    mandatory_constraints: Optional[str] = None
    row_count_min: Optional[int] = Field(default=None, ge=1)
    row_count_max: Optional[int] = Field(default=None, ge=1)
    feature_count_min: Optional[int] = Field(default=None, ge=1)
    feature_count_max: Optional[int] = Field(default=None, ge=1)
    target_description: Optional[str] = None
    # Oturum 3: varlık ve zorunlu filtreler
    primary_entity: Optional[str] = None
    is_novel_entity: bool = False
    mandatory_domain_terms: Optional[list[str]] = None
    incompatible_targets: Optional[list[str]] = None


class DatasetCandidate(BaseModel):
    """Kaynak deposundan dönen tek veri seti adayı."""

    name: str
    source: Literal["openml", "uci"]
    source_id: str
    description: Optional[str] = None
    row_count: Optional[int] = None
    feature_count: Optional[int] = None
    reported_task_type: Optional[str] = None
    score: float = 0.0
    default_target: Optional[str] = None
    # Kaynak metadata'sında yoksa None kalır; hiçbir değer tahmin edilmez.
    license: Optional[str] = None
    # Lisansın okunduğu kaynak adresi (lisans bilinmiyorsa anlam taşımaz).
    license_source: Optional[str] = None
    # not_fetched: ayrıntı istenmedi | fetched: alındı | unavailable: kaynak yanıt vermedi
    metadata_status: Literal["not_fetched", "fetched", "unavailable"] = "not_fetched"

    @computed_field
    @property
    def license_status(self) -> Literal["known", "unknown"]:
        return "known" if self.license else "unknown"

    @computed_field
    @property
    def target_status(self) -> Literal["known", "unknown"]:
        return "known" if self.default_target else "unknown"

    @computed_field
    @property
    def size_status(self) -> Literal["known", "partial", "unknown"]:
        known = (self.row_count is not None) + (self.feature_count is not None)
        return ("unknown", "partial", "known")[known]

    @computed_field
    @property
    def source_url(self) -> str:
        """Adayın resmi kaynak sayfası (HTTPS)."""
        if self.source == "openml":
            return f"https://www.openml.org/d/{self.source_id}"
        return f"https://archive.ics.uci.edu/dataset/{self.source_id}"


class ResearchResult(BaseModel):
    """Araştırma ajanının döndürdüğü nihai sonuç."""

    status: Literal["success", "partial", "failed", "no_suitable_dataset", "candidates_found"]
    dataset_id: Optional[int] = None
    dataset_name: Optional[str] = None
    source: Optional[str] = None
    source_dataset_id: Optional[str] = None
    file_path: Optional[str] = None
    row_count: Optional[int] = None
    column_count: Optional[int] = None
    # Yalnızca kaynağın bildirdiği lisans; bilinmiyorsa None / "unknown".
    license: Optional[str] = None
    license_status: Literal["known", "unknown"] = "unknown"
    license_source: Optional[str] = None
    source_url: Optional[str] = None
    suggested_target: Optional[str] = None
    # Aynı içerik (SHA-256) daha önce kayıtlıysa True; dataset_id mevcut kayıttır.
    already_registered: bool = False
    events: list[str] = Field(default_factory=list)
    error: Optional[str] = None
    # FR-02: Keşfedilen tüm adaylar (sıralanmış)
    all_candidates: list[DatasetCandidate] = Field(default_factory=list)
    total_candidates_found: Optional[int] = None
    candidates_shown: Optional[int] = None
    # Degraded / LLM durum bilgisi
    llm_provider_used: Optional[str] = None
    llm_intent_degraded: bool = False
    # Hata nedeni açıklamaları
    failure_reason: Optional[str] = None
    llm_rerank_failure_reason: Optional[str] = None
    # Yapılandırılmış araştırma çıktısı (Agent Workspace / Veri Keşfi ekranı)
    original_query: Optional[str] = None
    intent: Optional[dict] = None
    rejected_candidates: list[dict] = Field(default_factory=list)
    candidate_assessments: list[dict] = Field(default_factory=list)
    selection_rationale: Optional[str] = None
    validation: Optional[dict] = None
    source_counts: dict = Field(default_factory=dict)
    source_errors: list[str] = Field(default_factory=list)
    llm_calls_used: int = 0
    duration_seconds: Optional[float] = None
