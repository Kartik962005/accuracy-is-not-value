"""Preregistered statistics: Diebold-Mariano, circular block bootstrap, Kendall's tau, H1, H2, Holm.

All tests work on per-day values (one row per delivery day), because days are the unit of
independent-ish evidence. Days are correlated (weather spells), hence HAC variances for DM and
resampling whole 7-day blocks for confidence intervals.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import kendalltau, norm

N_BOOT = 4000
BLOCK = 7


def newey_west_var(x: np.ndarray, lags: int = 7) -> float:
    """Long-run variance of a series with Bartlett weights (Newey-West HAC)."""
    x = np.asarray(x, float) - np.mean(x)
    n = len(x)
    v = x @ x / n
    for k in range(1, min(lags, n - 1) + 1):
        v += 2 * (1 - k / (lags + 1)) * (x[k:] @ x[:-k]) / n
    return float(v)


def dm_test(loss_a: np.ndarray, loss_b: np.ndarray, lags: int = 7) -> tuple[float, float]:
    """Diebold-Mariano test of equal predictive loss on daily losses.

    d_t = loss_a - loss_b. Statistic = mean(d) / sqrt(HAC var / n). Returns (statistic, two-sided
    p-value). A negative statistic means model A had lower loss.
    """
    d = np.asarray(loss_a, float) - np.asarray(loss_b, float)
    n = len(d)
    var = newey_west_var(d, lags)
    if var <= 0:
        return float("nan"), float("nan")
    stat = d.mean() / np.sqrt(var / n)
    return float(stat), float(2 * norm.sf(abs(stat)))


def holm(pvalues: dict) -> dict:
    """Holm-Bonferroni adjusted p-values (keys preserved)."""
    items = sorted(pvalues.items(), key=lambda kv: kv[1])
    m = len(items)
    out, running = {}, 0.0
    for i, (k, p) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def block_indices(n: int, block: int = BLOCK, n_boot: int = N_BOOT,
                  seed: int = 0) -> np.ndarray:
    """Circular block bootstrap: (n_boot, n) arrays of day indices built from whole blocks."""
    rng = np.random.default_rng(seed)
    n_blocks = -(-n // block)
    starts = rng.integers(0, n, size=(n_boot, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % n
    return idx.reshape(n_boot, -1)[:, :n]


def bootstrap_ci(values: np.ndarray, stat=np.mean, alpha: float = 0.05,
                 **kw) -> tuple[float, float, float]:
    """(estimate, lower, upper) of ``stat`` over days with a circular block bootstrap."""
    values = np.asarray(values, float)
    idx = block_indices(len(values), **kw)
    boots = np.array([stat(values[i]) for i in idx])
    lo, hi = np.nanquantile(boots, [alpha / 2, 1 - alpha / 2])
    return float(stat(values)), float(lo), float(hi)


def day_model_matrix(scores: pd.DataFrame, column: str, models: list[str]) -> pd.DataFrame:
    """(day x model) table of one score column, restricted to days where all models exist."""
    m = scores.pivot_table(index="delivery_day", columns="model", values=column)
    return m[models].dropna()


@dataclass
class TauResult:
    tau: float
    lower: float
    upper: float
    days: int
    supported: bool | None


def h1_tau(scores: pd.DataFrame, models: list[str], threshold: float = 0.6,
           seed: int = 0) -> TauResult:
    """H1: Kendall's tau between mean-MAE and mean-regret rankings, with a block-bootstrap CI.

    Supported if tau < threshold and the upper 95% bound is below 1.
    """
    mae = day_model_matrix(scores, "mae", models)
    reg = day_model_matrix(scores, "regret_eur", models).loc[mae.index]
    a, b = mae.to_numpy(), reg.to_numpy()
    est = kendalltau(a.mean(0), b.mean(0)).statistic
    idx = block_indices(len(a), seed=seed)
    boots = np.array([kendalltau(a[i].mean(0), b[i].mean(0)).statistic for i in idx])
    lo, hi = np.nanquantile(boots, [0.025, 0.975])
    ok = bool(est < threshold and hi < 1) if len(a) else None
    return TauResult(float(est), float(lo), float(hi), len(a), ok)


@dataclass
class H2Result:
    corr_mae: float
    corr_shape: float
    diff: float
    lower: float
    upper: float
    days: int
    supported: bool | None


def h2_within_day(scores: pd.DataFrame, models: list[str], shape: str = "spearman",
                  seed: int = 0) -> H2Result:
    """H2: within each day, correlate regret with MAE and with a shape metric across models.

    Averages each correlation over days; supported if |shape corr| > |MAE corr| and the
    bootstrap CI of (|shape| - |MAE|) excludes 0.
    """
    reg = day_model_matrix(scores, "regret_eur", models)
    mae = day_model_matrix(scores, "mae", models).loc[reg.index]
    shp = day_model_matrix(scores, shape, models).loc[reg.index]

    def rowcorr(x, y):
        x = x - x.mean(1, keepdims=True)
        y = y - y.mean(1, keepdims=True)
        den = np.sqrt((x ** 2).sum(1) * (y ** 2).sum(1))
        with np.errstate(invalid="ignore", divide="ignore"):
            return (x * y).sum(1) / den

    c_mae = rowcorr(reg.to_numpy(), mae.to_numpy())
    c_shp = rowcorr(reg.to_numpy(), shp.to_numpy())
    diff = np.abs(c_shp) - np.abs(c_mae)
    est, lo, hi = bootstrap_ci(diff, np.nanmean, seed=seed)
    ok = bool(est > 0 and lo > 0) if len(diff) else None
    return H2Result(float(np.nanmean(c_mae)), float(np.nanmean(c_shp)), est, lo, hi, len(diff), ok)
