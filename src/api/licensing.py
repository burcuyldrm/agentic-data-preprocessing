"""Veri seti lisansı ve kaynağının API yanıtlarındaki ortak gösterimi."""

from typing import Literal, Optional

from pydantic import BaseModel

# `d`: sorgudaki datasets takma adı.
LICENSE_COLUMNS_SQL = "d.license, d.license_status, d.license_source, d.source_url"


class LicenseInfo(BaseModel):
    """Lisans kaynakta bildirilmemişse `license` null, durum `unknown` olur; tahmin yapılmaz."""

    license:        Optional[str] = None
    license_status: Literal["known", "unknown"] = "unknown"
    license_source: Optional[str] = None
    source_url:     Optional[str] = None


def license_fields(row) -> dict:
    """LICENSE_COLUMNS_SQL içeren satırdan LicenseInfo alanları (veri seti yoksa bilinmiyor)."""
    return {
        "license": row["license"],
        "license_status": row["license_status"] or "unknown",
        "license_source": row["license_source"],
        "source_url": row["source_url"],
    }
