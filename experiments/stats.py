"""Protokolün 8. bölümündeki istatistikler: kesin Wilcoxon, Holm, etki büyüklüğü, bootstrap."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product

import numpy as np
from scipy.stats import rankdata

from experiments.protocol import BOOTSTRAP_REPEATS, BOOTSTRAP_SEED, ZERO_TOLERANCE

MAX_EXACT_N = 20


@dataclass
class WilcoxonResult:
    n: int
    n_nonzero: int
    w_plus: float
    w_minus: float
    p_value: float            # tek yönlü: farklar > 0
    rank_biserial: float      # (W+ − W−) / (W+ + W−); fark yoksa 0


def relative_improvement(new, reference, task_type: str):
    """Pozitif değer `new` lehinedir."""
    if task_type == "classification":
        return (new - reference) / reference
    return (reference - new) / reference


def wilcoxon_exact(diffs) -> WilcoxonResult:
    """
    Tek yönlü (fark > 0) eşleştirilmiş Wilcoxon testi, Pratt sıfır işlemi.

    Sıfırlar sıralamaya katılır, sonra sıraları atılır. Dağılım bütün işaret
    atamaları sayılarak bulunur; bu nedenle eşit sıralarda da kesindir.
    """
    d = np.round(np.asarray(diffs, dtype=float), 12)
    if d.ndim != 1 or not len(d) or not np.isfinite(d).all():
        raise ValueError("Farklar boş olmayan, sonlu, tek boyutlu bir dizi olmalı.")
    d = np.where(np.abs(d) < ZERO_TOLERANCE, 0.0, d)
    ranks = rankdata(np.abs(d))
    keep = d != 0
    used, signs = ranks[keep], d[keep] > 0
    if not len(used):
        return WilcoxonResult(len(d), 0, 0.0, 0.0, 1.0, 0.0)
    if len(used) > MAX_EXACT_N:
        raise ValueError(f"Kesin dağılım en çok {MAX_EXACT_N} sıfırdan farklı fark için hesaplanır.")
    w_plus, w_minus = float(used[signs].sum()), float(used[~signs].sum())
    totals = np.array(list(product((0, 1), repeat=len(used))), dtype=float) @ used
    p_value = float(np.mean(totals >= w_plus - 1e-9))
    return WilcoxonResult(len(d), len(used), w_plus, w_minus, p_value, (w_plus - w_minus) / (w_plus + w_minus))


def holm(p_values: list[float]) -> list[float]:
    """Holm düzeltmeli p değerleri (girdi sırasıyla)."""
    order = np.argsort(p_values)
    adjusted, running = [0.0] * len(p_values), 0.0
    for rank, index in enumerate(order):
        running = max(running, min(1.0, (len(p_values) - rank) * p_values[index]))
        adjusted[index] = running
    return adjusted


def bootstrap_mean(values, lower: float = 2.5, upper: float = 97.5) -> tuple[float, float]:
    """Veri setlerini yeniden örnekleyen yüzdelik bootstrap sınırları."""
    x = np.asarray(values, dtype=float)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    means = x[rng.integers(0, len(x), size=(BOOTSTRAP_REPEATS, len(x)))].mean(axis=1)
    return float(np.percentile(means, lower)), float(np.percentile(means, upper))


def leave_one_out_range(values) -> tuple[float, float]:
    x = np.asarray(values, dtype=float)
    if len(x) < 2:
        return float("nan"), float("nan")
    means = (x.sum() - x) / (len(x) - 1)
    return float(means.min()), float(means.max())
