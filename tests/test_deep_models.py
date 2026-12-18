"""NHITS on synthetic history; foundation-model context building; real weights only if cached."""

import os
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from ainv.data.calendar import N_SLOTS
from ainv.features.history import FUNDAMENTALS, History
from ainv.models.foundation import CONTEXT_DAYS, covariate_context, price_context
from ainv.models.nhits import NHITS, NHITSNet


def _history(n_days=80, seed=0):
    rng = np.random.default_rng(seed)
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(n_days)]
    t = np.arange(N_SLOTS)
    shape = 40 * np.sin(2 * np.pi * (t - 30) / N_SLOTS)
    price = np.array([80 + 10 * np.sin(i / 7) + shape + rng.normal(0, 4, N_SLOTS)
                      for i in range(n_days)])
    fund = {k: pd.DataFrame(rng.uniform(1000, 5000, (n_days + 1, N_SLOTS)),
                            index=days + [days[-1] + timedelta(days=1)]) for k in FUNDAMENTALS}
    return History(pd.DataFrame(price, index=days), fund)


def test_nhits_shapes_and_learns():
    net = NHITSNet()
    assert net(__import__("torch").zeros(3, 7 * N_SLOTS)).shape == (3, N_SLOTS)
    hist = _history()
    target = date(2026, 3, 15)
    m = NHITS(steps=150)
    m.fit(hist.until(date(2026, 3, 8)), date(2026, 3, 8))
    f = m.predict(hist.until(target - timedelta(days=1)), target)
    actual = hist.price_row(target)
    assert f.shape == (N_SLOTS,) and np.isfinite(f).all()
    assert np.mean(np.abs(f - actual)) < np.mean(np.abs(actual - actual.mean()))


def test_foundation_context_is_28_days_before_target():
    hist = _history()
    target = date(2026, 3, 1)
    ctx = price_context(hist.until(target - timedelta(days=1)), target)
    assert ctx.shape == (CONTEXT_DAYS * N_SLOTS,)
    assert np.allclose(ctx[-N_SLOTS:], hist.price_row(target - timedelta(days=1)))
    past, future = covariate_context(hist.until(target - timedelta(days=1)), target)
    assert past["load_fc"].shape == (CONTEXT_DAYS * N_SLOTS,)
    assert future["res_fc"].shape == (N_SLOTS,)


def test_foundation_context_missing_is_none():
    hist = _history(n_days=20)
    assert price_context(hist, date(2026, 1, 21)) is None


@pytest.mark.skipif(not os.environ.get("HF_HOME"), reason="foundation-model weights not cached")
def test_foundation_models_run_on_cached_weights(monkeypatch):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    from ainv.models.foundation import Chronos2, Chronos2Covariates, TimesFM25

    hist = _history()
    target = date(2026, 3, 10)
    h = hist.until(target - timedelta(days=1))
    for cls in (Chronos2, Chronos2Covariates, TimesFM25):
        f = cls().predict(h, target)
        assert f.shape == (N_SLOTS,) and np.isfinite(f).all()
