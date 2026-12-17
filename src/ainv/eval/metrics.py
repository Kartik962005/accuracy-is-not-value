"""Per-day accuracy and shape metrics for one forecast curve against the actual curve.

Accuracy: MAE, RMSE (rMAE = MAE / naive-week MAE is computed when scores are aggregated).
No MAPE: German prices cross zero, so percentage errors explode.

Shape:
- Spearman and Pearson correlation between forecast and actual curves.
- Cheap-hit rate: share of the forecast's k cheapest quarter-hours that are among the actual k
  cheapest (k = 8, i.e. two hours). Dear-hit rate: the same for the k dearest.
- Spread error: |(forecast max - min) - (actual max - min)|.
"""

from __future__ import annotations

import numpy as np
from scipy.stats import pearsonr, spearmanr

K_HITS = 8


def mae(f: np.ndarray, a: np.ndarray) -> float:
    return float(np.mean(np.abs(np.asarray(f) - np.asarray(a))))


def rmse(f: np.ndarray, a: np.ndarray) -> float:
    return float(np.sqrt(np.mean((np.asarray(f) - np.asarray(a)) ** 2)))


def _corr(fn, f, a) -> float:
    if np.std(f) == 0 or np.std(a) == 0:
        return float("nan")
    return float(fn(f, a)[0])


def spearman(f: np.ndarray, a: np.ndarray) -> float:
    return _corr(spearmanr, f, a)


def pearson(f: np.ndarray, a: np.ndarray) -> float:
    return _corr(pearsonr, f, a)


def hit_rate(f: np.ndarray, a: np.ndarray, k: int = K_HITS, cheapest: bool = True) -> float:
    """Share of the forecast's k cheapest (or dearest) quarter-hours that are actually so."""
    f, a = np.asarray(f), np.asarray(a)
    order_f = np.argsort(f, kind="stable")
    order_a = np.argsort(a, kind="stable")
    if not cheapest:
        order_f, order_a = order_f[::-1], order_a[::-1]
    return len(set(order_f[:k]) & set(order_a[:k])) / k


def spread_error(f: np.ndarray, a: np.ndarray) -> float:
    return float(abs((np.max(f) - np.min(f)) - (np.max(a) - np.min(a))))


def day_metrics(f: np.ndarray, a: np.ndarray) -> dict[str, float]:
    """All per-day accuracy and shape metrics as a flat dict."""
    return {
        "mae": mae(f, a),
        "rmse": rmse(f, a),
        "spearman": spearman(f, a),
        "pearson": pearson(f, a),
        "cheap_hit": hit_rate(f, a, cheapest=True),
        "dear_hit": hit_rate(f, a, cheapest=False),
        "spread_err": spread_error(f, a),
    }
