"""
Ortak istek parametresi türleri.

SQLite tamsayıları 64 bittir; daha büyük değerler sorguda OverflowError (500)
yerine istek doğrulamasında 422 ile reddedilir.
"""

from typing import Annotated, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_DB_INT = 2**63 - 1
MAX_RANDOM_SEED = 2**32 - 1  # numpy ve scikit-learn 32 bit işaretsiz tohum kabul eder

DbInt = Annotated[int, Field(ge=-MAX_DB_INT, le=MAX_DB_INT)]
Offset = Annotated[int, Field(ge=0, le=MAX_DB_INT)]

_Count = Optional[Annotated[int, Field(ge=1, le=MAX_DB_INT)]]


class ResearchConstraints(BaseModel):
    """Kullanıcının araştırma kısıtları; boş metin ve 0 "kısıt yok" demektir."""

    model_config = ConfigDict(extra="forbid")

    row_count_min:     _Count = None
    row_count_max:     _Count = None
    feature_count_min: _Count = None
    feature_count_max: _Count = None
    task_type: Optional[Literal["classification", "regression"]] = None
    expected_target_variable: Optional[str] = Field(default=None, max_length=200)
    license: Optional[str] = Field(default=None, max_length=100)
    require_license: Optional[bool] = None

    @field_validator("*", mode="before")
    @classmethod
    def _empty_is_none(cls, value, info):
        if value == "" or (info.field_name.endswith(("_min", "_max")) and value in (0, "0")):
            return None
        return value

    @model_validator(mode="after")
    def _ordered_ranges(self):
        for name in ("row_count", "feature_count"):
            low, high = getattr(self, f"{name}_min"), getattr(self, f"{name}_max")
            if low is not None and high is not None and low > high:
                raise ValueError(f"{name}_min, {name}_max değerinden büyük olamaz.")
        return self

    def to_dict(self) -> dict:
        return self.model_dump(exclude_none=True)
