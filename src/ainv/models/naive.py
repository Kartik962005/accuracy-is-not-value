"""Naive benchmarks (models 1 and 2).

- Naive-D-1: tomorrow = the latest known day (the issue day D).
- Naive-week: tomorrow = the same weekday one week earlier (target - 7).
"""

from __future__ import annotations

from datetime import date

import numpy as np

from ainv.features.history import History
from ainv.models.base import Forecaster, lag_row


class NaiveD1(Forecaster):
    """Repeat the issue day's 96 prices."""

    name = "naive_d1"

    def predict(self, hist: History, target: date) -> np.ndarray:
        row = lag_row(hist, target, 1)
        if row is None:
            raise ValueError(f"naive_d1: no prices for {target} - 1 day")
        return row


class NaiveWeek(Forecaster):
    """Repeat the same weekday one week earlier."""

    name = "naive_week"

    def predict(self, hist: History, target: date) -> np.ndarray:
        row = lag_row(hist, target, 7)
        if row is None:
            raise ValueError(f"naive_week: no prices for {target} - 7 days")
        return row
