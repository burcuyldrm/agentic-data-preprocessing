"""
FastAPI uygulama giriş noktası.

Çalıştırma:
  uvicorn src.api.main:app --reload
"""

import logging
import os

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import src.config as config
from src.api.errors import register_error_handlers
from src.api.rate_limit import RateLimitMiddleware
from src.api.routers import auth as auth_router
from src.api.routers import analysis as analysis_router
from src.api.routers import runs as runs_router
from src.api.routers import datasets as datasets_router
from src.api.routers import memory_router
from src.api.routers import research as research_router
from src.api.routers import system as system_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(application: FastAPI):
    # Başlangıçta yarıda kalan işleri 'interrupted' olarak işaretle (BE-02)
    try:
        from src.api.routers.analysis import mark_interrupted_jobs
        n = mark_interrupted_jobs(config.DB_PATH)
        if n:
            logger.warning("Başlatma: %d yarım kalmış iş 'interrupted' olarak işaretlendi.", n)
    except Exception as exc:
        logger.error("Başlangıç iş işaretleme hatası (kritik değil): %s", exc)
    yield


app = FastAPI(
    title="Agentic Data Preprocessing API",
    description=(
        "Çok ajanlı otonom veri analizi ve ön işleme sistemi — "
        "Deneyim Belleği ve Özdenetim Mekanizmalarına Sahip"
    ),
    version="0.1.0",
    lifespan=lifespan,
)

# NFR-01: tüm hata yanıtlarında ortak biçim, yakalanmayan istisnalarda güvenli 500.
register_error_handlers(app)

# NFR-04: istek sınırlama. CORS'tan önce eklenir; böylece 429 yanıtı da CORS başlığı alır.
app.add_middleware(RateLimitMiddleware)

# CORS — Mimari notu: Laravel backend PHP üzerinden sunucu taraflı proxy yapıyor;
# tarayıcı FastAPI'ye doğrudan bağlanmıyor. Bu CORS yapılandırması yalnızca
# direkt API erişimine (Swagger UI, geliştirme araçları) izin vermek içindir.
# Üretimde CORS_ORIGINS ortam değişkeniyle kısıtlanmalıdır.
_raw_origins = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:8080,http://127.0.0.1:8080,http://localhost:8081,http://127.0.0.1:8081",
)
_cors_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth_router.router)
app.include_router(analysis_router.router)
app.include_router(runs_router.router)        # BE-01: analiz geçmişi
app.include_router(runs_router.results_router)  # GET /results/{job_id}
app.include_router(datasets_router.router)    # veri seti meta verisi
app.include_router(memory_router.router)      # deneyim belleği
app.include_router(research_router.router)    # FR-02/FR-03: araştırma ajanı
app.include_router(system_router.router)      # Python Stack Core: sistem durumu
