import os

# JWT auth testlerinden önce set edilmesi gereken env değişkenleri.
os.environ.setdefault("SECRET_KEY", "test-secret-key-for-pytest-only")
os.environ.setdefault("ACCESS_TOKEN_EXPIRE_MINUTES", "30")

# LLM sağlayıcı her zaman stub olarak başlar; src/core/config.py'deki load_dotenv()
# conftest'ten sonra çalışır ve var olan değerleri ezmez (override=False varsayılan).
# Bu sayede .env'de LLM_PROVIDER=gemini olsa bile testler stub kullanır.
# Gerçek Gemini entegrasyon testi için ayrı smoke script kullanılır.
os.environ.setdefault("LLM_PROVIDER", "stub")
