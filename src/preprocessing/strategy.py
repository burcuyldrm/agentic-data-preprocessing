"""
Veri dağılımına göre sayısal ön işleme strateji seçimi.
"""

import pandas as pd


def select_preprocessing_strategy(
    X_train: pd.DataFrame,
    numeric_columns: list,
) -> dict:
    """
    Eğitim verisinin dağılımına göre sayısal ön işleme stratejilerini belirler.

    Karar kuralı (her sayısal sütun için):
      - Sütun sabit (sıfır varyans), tümü NaN veya skewness tanımsızsa
        → imputer="median", scaler="standard"  (muhafazakâr varsayılan)
      - |skewness| >= 1  → imputer="median", scaler="robust"
      - |skewness| < 1   → imputer="mean",   scaler="standard"

    Not: pandas sürümüne göre sabit sütunlar için skew() NaN veya 0.0
    döndürebilir. Her ikisi de açık varyans kontrolü ile ele alınır.
    """
    strategies = {}

    for column in numeric_columns:
        series = X_train[column]

        # Sıfır varyans ya da tanımsız istatistik — pandas sürümünden bağımsız kontrol
        is_constant = series.dropna().nunique() <= 1

        if is_constant:
            # Sabit veya tümü-NaN sütun: güvenli varsayılan
            imputer = "median"
            scaler = "standard"
            skewness_val: float | None = None
        else:
            skewness = series.skew()

            if pd.isna(skewness):
                # Hesaplanamayan skewness (örn. yeterli gözlem yok)
                imputer = "median"
                scaler = "standard"
                skewness_val = None
            elif abs(skewness) >= 1:
                imputer = "median"
                scaler = "robust"
                skewness_val = round(float(skewness), 4)
            else:
                imputer = "mean"
                scaler = "standard"
                skewness_val = round(float(skewness), 4)

        strategies[column] = {
            "skewness": skewness_val,
            "imputer":  imputer,
            "scaler":   scaler,
        }

    return strategies
