"""OLS regression (model 3).

For each target day t and slot s:
    price[t, s] ~ price[t-1, s] + price[t-7, s] + slot dummy (96) + seasonal sin/cos
Fitted on all past days at each weekly refit. Its daily mean also serves as the level
forecast L-hat that anchors the decision-focused models.

Provisional: the exact Mukherjee & Panda (2026) feature list is to be matched once their
replication package is available.
"""

from __future__ import annotations

from datetime import date

import numpy as np
from sklearn.linear_model import LinearRegression

from ainv.data.calendar import N_SLOTS
from ainv.features.history import History
from ainv.models.base import Forecaster, lag_row, seasonal, training_days


def _design(lag1: np.ndarray, lag7: np.ndarray, target: date) -> np.ndarray:
    dummies = np.eye(N_SLOTS)
    seas = np.tile(seasonal(target), (N_SLOTS, 1))
    return np.column_stack([lag1, lag7, dummies, seas])


class OLS(Forecaster):
    """Linear regression on same-slot lags 1 and 7 days, slot dummies and seasonality."""

    name = "ols"
    trainable = True

    def __init__(self) -> None:
        self.model: LinearRegression | None = None

    def fit(self, hist: History, train_end: date) -> None:
        xs, ys = [], []
        for t in training_days(hist, train_end):
            l1, l7 = lag_row(hist, t, 1), lag_row(hist, t, 7)
            if l1 is None or l7 is None:
                continue
            y = hist.price.loc[t].to_numpy(float)
            ok = ~np.isnan(y)
            xs.append(_design(l1, l7, t)[ok])
            ys.append(y[ok])
        if not xs:
            raise ValueError("ols: no training data")
        self.model = LinearRegression(fit_intercept=False).fit(np.vstack(xs), np.concatenate(ys))

    def predict(self, hist: History, target: date) -> np.ndarray:
        l1, l7 = lag_row(hist, target, 1), lag_row(hist, target, 7)
        if self.model is None or l1 is None or l7 is None:
            raise ValueError(f"ols: cannot predict {target}")
        return self.model.predict(_design(l1, l7, target))

    def level(self, hist: History, target: date) -> float:
        """Daily level forecast L-hat: the mean of the OLS curve."""
        return float(self.predict(hist, target).mean())
