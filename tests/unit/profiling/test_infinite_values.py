"""M2: sonsuz değerler eksik sayılır; sonsuz içermeyen veri hiç değişmez."""

import numpy as np
import pandas as pd

from src.profiling.extended import build_extended_profile
from src.profiling.loader import load_dataset, replace_infinite


def test_finite_data_is_returned_untouched():
    df = pd.DataFrame({"a": [1.0, np.nan], "b": [1, 2], "c": ["inf", "x"]})
    assert replace_infinite(df) is df
    assert df.attrs == {}


def test_infinite_values_become_missing(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("a,b\ninf,1\n-inf,2\n3.5,3\n")
    df = load_dataset(str(path))
    assert df["a"].isna().tolist() == [True, True, False]
    assert df["b"].tolist() == [1, 2, 3]


def test_extended_profile_handles_raw_infinite_values():
    df = pd.DataFrame({"a": [np.inf, -np.inf] + list(np.arange(30.0) / 7), "t": ["x", "y"] * 16})
    profile = build_extended_profile(df, "t", "classification")
    assert profile["column_details"]["a"]["missing_count"] == 2
    assert profile["column_details"]["a"]["mean"] is not None
    assert any("2 sonsuz" in w for w in profile["warnings"])
