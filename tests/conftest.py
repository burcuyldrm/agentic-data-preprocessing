import os

# JWT auth testlerinden önce set edilmesi gereken env değişkenleri.
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "30")

# LLM sağlayıcısını stub olarak zorla — .env'de gemini/openai tanımlı olsa bile
# otomatik test süiti gerçek API çağrısı yapmamalıdır (AI-03 bütçe tükenmesi riski).
# os.environ["LLM_PROVIDER"] yerine hard-assign: setdefault, shell'de set edilmiş
# ortam değişkenlerini geçmez; burada zorunlu güvence istiyoruz.
os.environ["LLM_PROVIDER"] = "stub"

# Test izolasyonu: FastAPI lifespan ve config.DB_PATH kullanan router'lar
# (research, workflow) gerçek agentic_preprocessing.db dosyasına YAZMAMALIDIR.
# Önceden bazı testler gerçek DB'ye datasets kaydı ekliyordu. src.config
# import edilmeden önce geçici bir DB yolu zorlanır (load_dotenv mevcut
# ortam değişkenini ezmez).
import tempfile as _tempfile

_TEST_DB_DIR = _tempfile.mkdtemp(prefix="adi-pytest-")
os.environ["DB_PATH"] = os.path.join(_TEST_DB_DIR, "pytest_default.db")
# Yüklenen CSV'ler ve araştırma indirmeleri de repo dışında tutulur.
os.environ["UPLOAD_DIR"] = os.path.join(_TEST_DB_DIR, "uploads")
os.environ["RESEARCH_STORAGE_DIR"] = os.path.join(_TEST_DB_DIR, "research")


import pytest


@pytest.fixture(autouse=True)
def _no_candidate_metadata_requests(request, monkeypatch):
    """Aday metadata zenginleştirmesi gerçek ağa çıkmasın (yalnızca `network` testlerinde açık)."""
    if request.node.get_closest_marker("network") is None:
        monkeypatch.setattr("src.agents.research_agent.enrich_candidate", lambda c: c)



@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """Süreç içi istek sayaçları testler arasında birikmemelidir (sınırlama açık kalır)."""
    from src.api.rate_limit import limiter
    limiter.reset()
    yield
