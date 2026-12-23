"""
Veri yükleme — CSV okuma ve temel doğrulama.
"""

from pathlib import Path

import pandas as pd


class DatasetLoadError(ValueError):
    """Beklenen veri yükleme hatası; mesajı kullanıcıya gösterilebilir."""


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
        raise DatasetLoadError(
            "CSV dosyası okunamadı: biçim bozuk veya karakter kodlaması UTF-8 değil."
        ) from exc

    if df.empty:
        raise DatasetLoadError("Veri seti boş.")

    return df
