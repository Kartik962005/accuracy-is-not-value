"""Models on synthetic history, projection, no-future-price rule, and metric toy answers."""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from ainv.config import price_limits
from ainv.data.calendar import N_SLOTS
from ainv.eval.metrics import day_metrics, hit_rate, mae, rmse, spearman, spread_error
from ainv.features.history import FUNDAMENTALS, History
from ainv.models.base import refit_anchor
from ainv.models.projection import anchor, project
from ainv.models.registry import STATISTICAL, Ensemble, refit_anchor_28


def _synthetic_history(n_days=120, start=date(2026, 1, 1), seed=0) -> History:
    rng = np.random.default_rng(seed)
    days = [start + timedelta(days=i) for i in range(n_days)]
    slot = np.arange(N_SLOTS)
    shape = 40 * np.sin(2 * np.pi * (slot - 30) / 96)
    level = 80 + 10 * np.sin(np.arange(n_days) / 7)
    price = level[:, None] + shape[None, :] + rng.normal(0, 5, (n_days, N_SLOTS))
    fund = {k: pd.DataFrame(rng.uniform(1000, 5000, (n_days + 1, N_SLOTS)),
                            index=days + [days[-1] + timedelta(days=1)]) for k in FUNDAMENTALS}
    return History(pd.DataFrame(price, index=days), fund)


def test_refit_anchor_is_sunday():
    assert refit_anchor(date(2026, 12, 17)).weekday() == 6
    assert refit_anchor(date(2026, 12, 20)) == date(2026, 12, 20)


def test_refit_anchor_28_steps_every_four_weeks():
    a = refit_anchor_28(date(2026, 12, 17))
    assert a <= date(2026, 12, 17) and (date(2026, 12, 17) - a).days < 28
    assert refit_anchor_28(a) == a and refit_anchor_28(a + timedelta(days=27)) == a


def test_no_future_prices():
    """Price lags never include delivery day D+1 or later."""
    hist = _synthetic_history()
    issue = date(2026, 3, 1)
    cut = hist.until(issue)
    assert max(cut.price.index) == issue
    assert max(cut.fund["load_fc"].index) == issue + timedelta(days=1)


def test_ensemble_produces_all_models_within_limits():
    hist = _synthetic_history()
    target = date(2026, 4, 20)
    out = Ensemble(STATISTICAL).forecast(hist.until(target - timedelta(days=1)), target)
    assert set(out) == {"naive_d1", "naive_week", "ols", "histgb", "lear", "ew3", "histgb_fund"}
    floor, cap = price_limits(target)
    for v in out.values():
        assert v.shape == (N_SLOTS,) and np.isfinite(v).all()
        assert (v >= floor).all() and (v <= cap).all()
    assert np.allclose(out["ew3"], (out["ols"] + out["histgb"] + out["lear"]) / 3)
    actual = hist.price_row(target)
    assert mae(out["ols"], actual) < mae(out["naive_week"], actual) * 1.5


def test_projection():
    floor, cap = price_limits()
    v = project(np.array([floor - 100, 0.0, cap + 100]))
    assert v.tolist() == [floor, 0.0, cap]
    a = anchor(np.array([1.0, 2.0, 6.0]), 10.0)
    assert a.mean() == pytest.approx(10.0) and np.allclose(np.diff(a), [1.0, 4.0])


def test_metrics_known_answers():
    f = np.array([1.0, 2.0, 3.0, 4.0])
    a = np.array([2.0, 2.0, 2.0, 6.0])
    assert mae(f, a) == pytest.approx(1.0)
    assert rmse(f, a) == pytest.approx(np.sqrt(1.5))
    assert spearman(f, f * 2) == pytest.approx(1.0)
    assert spread_error(f, a) == pytest.approx(1.0)
    x = np.arange(20.0)
    assert hit_rate(x, x) == 1.0 and hit_rate(x, -x) == 0.0
    assert hit_rate(x, x, cheapest=False) == 1.0
    m = day_metrics(x, x)
    assert m["mae"] == 0 and m["cheap_hit"] == 1.0
