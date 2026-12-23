"""
Ortam değişkenlerinden uygulama ayarlarını yükler.
Değerler .env dosyasından okunur; dosya yoksa os ortam değişkenleri kullanılır.
"""

import logging
import os
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

DB_PATH: str = os.getenv("DB_PATH", "agentic_preprocessing.db")

_SECRET_KEY_DEFAULT = "CHANGE_ME_before_production"
# Boş değer (ör. docker compose'da tanımsız değişken) varsayılan sayılır.
SECRET_KEY: str = os.getenv("SECRET_KEY") or _SECRET_KEY_DEFAULT

APP_ENV: str = os.getenv("APP_ENV", "development").lower().strip()
_MIN_SECRET_KEY_LENGTH = 32

if APP_ENV == "production" and (
    SECRET_KEY == _SECRET_KEY_DEFAULT or len(SECRET_KEY) < _MIN_SECRET_KEY_LENGTH
):
    raise RuntimeError(
        "APP_ENV=production iken SECRET_KEY ayarlanmalı ve en az "
        f"{_MIN_SECRET_KEY_LENGTH} karakter olmalıdır: "
        "python -c \"import secrets; print(secrets.token_hex(32))\""
    )

if SECRET_KEY == _SECRET_KEY_DEFAULT:
    logger.warning(
        "SECRET_KEY ortam değişkeni ayarlanmamış veya varsayılan değer kullanılıyor. "
        "Üretim ortamında güçlü rastgele bir değer kullanın: "
        "python -c \"import secrets; print(secrets.token_hex(32))\""
    )

ALGORITHM: str = "HS256"

ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
    os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "30")
)
