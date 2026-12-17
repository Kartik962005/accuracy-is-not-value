"""LEAR (model 5): one LASSO per quarter-hour slot on asinh-transformed prices.

Following Lago et al. (2021): prices are normalised by the training median and MAD and passed
through asinh (which tames spikes and handles negative prices). For each of the 96 slots a
``LassoLarsIC(criterion="aic")`` is fitted on the issue day's, the day before's and the
week-ago day's 96 prices (all transformed) plus weekday dummies. Up to 728 days of history are
used; at launch only ~17 months of 15-minute data exist (a planned deviation).

When there are fewer training days than features, AIC needs a noise-variance estimate; we pass
the residual variance of a same-slot lag-1 regression.
"""

from __future__ import annotations

from datetime import date

import numpy as np
from scipy.stats import median_abs_deviation
from sklearn.linear_model import LassoLarsIC

from ainv.data.calendar import N_SLOTS
from ainv.features.history import History
from ainv.models.base import Forecaster, lag_row, training_days

LAGS = (1, 2, 7)
MAX_DAYS = 728


class LEAR(Forecaster):
    """LASSO-estimated autoregressive model, one LASSO per slot."""

    name = "lear"
    trainable = True

    def __init__(self) -> None:
        self.models: list[LassoLarsIC | None] = []
        self.median = 0.0
        self.mad = 1.0

    def _t(self, p: np.ndarray) -> np.ndarray:
        return np.arcsinh((p - self.median) / self.mad)

    def _inv(self, y: np.ndarray) -> np.ndarray:
        return np.sinh(y) * self.mad + self.median

    def _x(self, hist: History, target: date) -> np.ndarray | None:
        rows = [lag_row(hist, target, k) for k in LAGS]
        if any(r is None for r in rows):
            return None
        dow = np.zeros(7)
        dow[target.weekday()] = 1.0
        return np.concatenate([self._t(r) for r in rows] + [dow])

    def fit(self, hist: History, train_end: date) -> None:
        days = training_days(hist, train_end, MAX_DAYS)
        prices = hist.price.loc[days].to_numpy(float)
        self.median = float(np.nanmedian(prices))
        self.mad = float(median_abs_deviation(prices, axis=None, nan_policy="omit",
                                              scale="normal")) or 1.0
        xs, ys, used = [], [], []
        for t in days:
            x = self._x(hist, t)
            if x is not None:
                xs.append(x)
                ys.append(self._t(hist.price.loc[t].to_numpy(float)))
                used.append(t)
        if len(xs) < 30:
            raise ValueError("lear: fewer than 30 training days")
        x_all, y_all = np.vstack(xs), np.vstack(ys)
        lag1_col = np.arange(N_SLOTS)
        self.models = []
        for s in range(N_SLOTS):
            y = y_all[:, s]
            ok = ~np.isnan(y)
            x, y = x_all[ok], y[ok]
            noise = None
            if len(y) <= x.shape[1] + 1:
                b = np.polyfit(x[:, lag1_col[s]], y, 1)
                noise = float(np.var(y - np.polyval(b, x[:, lag1_col[s]]))) or 1e-6
            self.models.append(LassoLarsIC(criterion="aic", noise_variance=noise).fit(x, y))

    def predict(self, hist: History, target: date) -> np.ndarray:
        x = self._x(hist, target)
        if not self.models or x is None:
            raise ValueError(f"lear: cannot predict {target}")
        y = np.array([m.predict(x[None, :])[0] for m in self.models])
        return self._inv(y)
