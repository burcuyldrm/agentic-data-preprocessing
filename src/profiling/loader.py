"""
Veri yükleme — CSV okuma ve temel doğrulama.
"""

import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


class DatasetLoadError(ValueError):
    """Beklenen veri yükleme hatası; mesajı kullanıcıya gösterilebilir."""


def csv_error_message(exc: Exception) -> str:
    """pandas okuma hatasını kullanıcıya yönelik Türkçe açıklamaya çevirir."""
    if isinstance(exc, UnicodeError):
        return ("Dosyanın karakter kodlaması UTF-8 değil. Dosyayı UTF-8 olarak kaydedip yeniden deneyin "
                "(Excel: Farklı Kaydet → \"CSV UTF-8\").")
    if isinstance(exc, pd.errors.EmptyDataError):
        return "CSV dosyası boş."
    text = str(exc)
    if "EOF inside string" in text:
        return "CSV biçimi bozuk: kapanmayan tırnak işareti var."
    match = re.search(r"Expected (\d+) fields in line (\d+), saw (\d+)", text)
    if match:
        expected, line, saw = match.groups()
        return (f"CSV biçimi bozuk: {line}. satırda {saw} sütun var, {expected} bekleniyordu. "
                "Virgül içeren değerleri tırnak içine alın.")
    return "CSV biçimi bozuk veya dosya okunamıyor."


def replace_infinite(df: pd.DataFrame) -> pd.DataFrame:
    """
    ±inf değerlerini eksik değere (NaN) çevirir; sayısı df.attrs["infinite_values"] içindedir.

    Sonsuz değer yoksa aynı nesne değiştirilmeden döner.
    """
    floats = df.select_dtypes(include=["float"])
    count = int(np.isinf(floats.to_numpy()).sum()) if len(floats.columns) else 0
    if not count:
        return df
    logger.warning("Veri setindeki %d sonsuz (±inf) değer eksik değer sayıldı.", count)
    cleaned = df.replace([np.inf, -np.inf], np.nan)
    cleaned.attrs["infinite_values"] = count
    return cleaned


def load_dataset(file_path: str) -> pd.DataFrame:
    """
    CSV dosyasını okuyarak pandas DataFrame döndürür.
    """

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(
            f"Dosya bulunamadı: {file_path}"
        )

    if path.suffix.lower() != ".csv":
        raise DatasetLoadError("Yalnızca CSV dosyaları destekleniyor.")

    try:
        df = pd.read_csv(path)
    except pd.errors.EmptyDataError as exc:
        raise DatasetLoadError("Veri seti boş.") from exc
    except (pd.errors.ParserError, UnicodeDecodeError) as exc:
        raise DatasetLoadError(csv_error_message(exc)) from exc

    if df.empty:
        raise DatasetLoadError("Veri seti boş.")

    return replace_infinite(df)
