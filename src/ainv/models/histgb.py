"""Histogram gradient boosting (model 4) and its fundamentals variant (model 7).

One row per (target day, slot). Base features: same-slot prices 1, 2 and 7 days back, the
issue day's mean/min/max, slot, weekday and month. The fundamentals model adds the target day's
load, wind+solar and residual-load forecasts (slot value and daily mean) and a holiday flag.
Residual load (load minus wind minus solar) is the strongest single driver of German prices.

Provisional hyperparameters (to be matched to Mukherjee & Panda 2026 for model 4).
"""

from __future__ import annotations

from datetime import date

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

from ainv.data.calendar import N_SLOTS
from ainv.features.history import History
from ainv.models.base import SLOT_IDX, Forecaster, is_holiday, lag_row, training_days

HGB_PARAMS = {"max_iter": 300, "learning_rate": 0.05, "max_leaf_nodes": 31, "random_state": 0}


def _base(hist: History, target: date) -> np.ndarray | None:
    l1, l2, l7 = (lag_row(hist, target, k) for k in (1, 2, 7))
    if l1 is None or l2 is None or l7 is None:
        return None
    ones = np.ones(N_SLOTS)
    return np.column_stack([l1, l2, l7, ones * l1.mean(), ones * l1.min(), ones * l1.max(),
                            SLOT_IDX, ones * target.weekday(), ones * target.month])


def _fund(hist: History, target: date) -> np.ndarray | None:
    f = hist.fundamentals_row(target)
    if f is None or any(np.isnan(v).all() for v in f.values()):
        return None
    f = {k: np.where(np.isnan(v), np.nanmean(v), v) for k, v in f.items()}
    ones = np.ones(N_SLOTS)
    return np.column_stack([f["load_fc"], f["res_fc"], f["residual_load"],
                            ones * f["load_fc"].mean(), ones * f["res_fc"].mean(),
                            ones * f["residual_load"].mean(), ones * is_holiday(target)])


class HistGB(Forecaster):
    """Gradient boosting on lagged prices and calendar features."""

    name = "histgb"
    trainable = True
    use_fundamentals = False

    def __init__(self) -> None:
        self.model: HistGradientBoostingRegressor | None = None

    def _x(self, hist: History, target: date) -> np.ndarray | None:
        base = _base(hist, target)
        if base is None or not self.use_fundamentals:
            return base
        fund = _fund(hist, target)
        return None if fund is None else np.column_stack([base, fund])

    def fit(self, hist: History, train_end: date) -> None:
        xs, ys = [], []
        for t in training_days(hist, train_end):
            x = self._x(hist, t)
            if x is None:
                continue
            y = hist.price.loc[t].to_numpy(float)
            ok = ~np.isnan(y)
            xs.append(x[ok])
            ys.append(y[ok])
        if not xs:
            raise ValueError(f"{self.name}: no training data")
        self.model = HistGradientBoostingRegressor(**HGB_PARAMS).fit(np.vstack(xs),
                                                                      np.concatenate(ys))

    def predict(self, hist: History, target: date) -> np.ndarray:
        x = self._x(hist, target)
        if self.model is None or x is None:
            raise ValueError(f"{self.name}: cannot predict {target}")
        return self.model.predict(x)


class HistGBFundamentals(HistGB):
    """Model 4 plus load, wind and solar forecasts, residual load and a holiday flag."""

    name = "histgb_fund"
    use_fundamentals = True
