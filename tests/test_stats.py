"""Statistics: DM by hand, HAC, Holm, block bootstrap reproducibility, H1 and H2 on synthetic scores."""

import numpy as np
import pandas as pd
import pytest

from ainv.eval.stats import (
    block_indices,
    bootstrap_ci,
    dm_test,
    h1_tau,
    h2_within_day,
    holm,
    newey_west_var,
)


def test_dm_by_hand_without_lags():
    """d = [1, 2, 3, 2]: mean 2, var (lag 0) = (1+0+1+0)/4 = 0.5, stat = 2 / sqrt(0.5/4)."""
    a = np.array([3.0, 4.0, 5.0, 4.0])
    b = np.array([2.0, 2.0, 2.0, 2.0])
    stat, p = dm_test(a, b, lags=0)
    assert stat == pytest.approx(2 / np.sqrt(0.5 / 4))
    assert p < 0.001
    assert newey_west_var(a - b, 0) == pytest.approx(0.5)


def test_dm_hac_adds_autocovariance():
    rng = np.random.default_rng(0)
    x = np.cumsum(rng.normal(size=200)) * 0.1 + rng.normal(size=200)
    assert newey_west_var(x, 7) > newey_west_var(x, 0)


def test_holm():
    adj = holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})


def test_bootstrap_reproducible():
    """Fixed seed gives the same interval; the true mean lies inside it."""
    rng = np.random.default_rng(1)
    v = rng.normal(5, 1, 140)
    r1 = bootstrap_ci(v, seed=42)
    r2 = bootstrap_ci(v, seed=42)
    assert r1 == r2 and r1[1] < 5 < r1[2]
    idx = block_indices(10, block=7, n_boot=3, seed=0)
    assert idx.shape == (3, 10)
    assert all((np.diff(row[:7]) % 10 == 1).all() for row in idx)


def _scores(n_days=60, flip=True, seed=0):
    rng = np.random.default_rng(seed)
    models = [f"m{i}" for i in range(6)]
    rows = []
    for d in range(n_days):
        for i, m in enumerate(models):
            mae = 10 + i + rng.normal(0, 0.5)
            regret = (10 + (5 - i if flip else i)) + rng.normal(0, 0.5)
            rows.append({"delivery_day": f"2026-01-{d:03d}", "model": m, "mae": mae,
                         "regret_eur": regret, "spearman": -regret / 20 + rng.normal(0, 0.01)})
    return pd.DataFrame(rows), models


def test_h1_detects_rank_flip_and_agreement():
    s, models = _scores(flip=True)
    r = h1_tau(s, models)
    assert r.tau < -0.6 and r.supported
    s, models = _scores(flip=False)
    r = h1_tau(s, models)
    assert r.tau == pytest.approx(1.0) and not r.supported


def test_h2_shape_beats_mae_when_it_tracks_regret():
    s, models = _scores(flip=True)
    r = h2_within_day(s, models)
    assert abs(r.corr_shape) > abs(r.corr_mae) and r.supported
