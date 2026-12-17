"""Shared model interface and training-set helpers.

Every model predicts 96 slot prices (EUR/MWh) for a target delivery day from a ``History`` cut
at the issue day (target - 1). Trainable models are fitted on target days up to a weekly refit
anchor (the latest Sunday on or before the issue day), so refits happen once a week.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date, timedelta

import holidays
import numpy as np

from ainv.data.calendar import N_SLOTS, fill_slot_gaps
from ainv.features.history import History

DE_HOLIDAYS = holidays.country_holidays("DE", years=range(2024, 2031))


def refit_anchor(issue_day: date) -> date:
    """Latest Sunday on or before ``issue_day`` (Monday=0 ... Sunday=6)."""
    return issue_day - timedelta(days=(issue_day.weekday() + 1) % 7)


class Forecaster(ABC):
    """A day-ahead price forecaster."""

    name: str = "base"
    trainable: bool = False

    def fit(self, hist: History, train_end: date) -> None:  # noqa: B027
        """Fit on target days up to and including ``train_end``. No-op for naive models."""

    @abstractmethod
    def predict(self, hist: History, target: date) -> np.ndarray:
        """Return 96 slot prices for ``target`` using only ``hist`` (cut at target - 1)."""


def lag_row(hist: History, target: date, lag: int) -> np.ndarray | None:
    """Slot prices of ``target - lag`` days with the spring gap filled, or None if missing."""
    row = hist.price_row(target - timedelta(days=lag))
    return None if row is None else fill_slot_gaps(row)


def seasonal(target: date) -> np.ndarray:
    """sin/cos of the day of year (annual cycle) and of the weekday (weekly cycle)."""
    doy = target.timetuple().tm_yday / 365.25
    dow = target.weekday() / 7
    return np.array([np.sin(2 * np.pi * doy), np.cos(2 * np.pi * doy),
                     np.sin(2 * np.pi * dow), np.cos(2 * np.pi * dow)])


def is_holiday(day: date) -> float:
    """1.0 on a German public holiday, else 0.0."""
    return float(day in DE_HOLIDAYS)


def training_days(hist: History, train_end: date, max_days: int | None = None) -> list[date]:
    """Target days with a complete price row, up to ``train_end``, most recent ``max_days``."""
    days = [d for d in hist.price.index if d <= train_end]
    return days[-max_days:] if max_days else days


SLOT_IDX = np.arange(N_SLOTS)
