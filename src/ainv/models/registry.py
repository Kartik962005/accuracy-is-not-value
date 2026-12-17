"""Run all wave-1 statistical models for a target day, with weekly refits cached.

``Ensemble.forecast(hist, target)`` returns ``{model_name: 96 projected slot prices}`` for every
model that could produce a forecast. EW3 is the equal-weight mean of the projected OLS, HistGB
and LEAR forecasts (only when all three exist). Models that fail are skipped and reported in
``errors`` so a missing model is logged, never silently filled.
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from ainv.features.history import History
from ainv.models.base import Forecaster, refit_anchor
from ainv.models.histgb import HistGB, HistGBFundamentals
from ainv.models.lear import LEAR
from ainv.models.naive import NaiveD1, NaiveWeek
from ainv.models.ols import OLS
from ainv.models.projection import project

EW3_MEMBERS = ("ols", "histgb", "lear")
MODEL_ORDER = ("naive_d1", "naive_week", "ols", "histgb", "lear", "ew3", "histgb_fund")


def make_models() -> list[Forecaster]:
    return [NaiveD1(), NaiveWeek(), OLS(), HistGB(), LEAR(), HistGBFundamentals()]


class Ensemble:
    """Holds fitted models and refits trainable ones when the weekly anchor changes."""

    def __init__(self) -> None:
        self.models = make_models()
        self.anchor: date | None = None
        self.errors: dict[str, str] = {}

    def _refit(self, hist: History, anchor: date) -> None:
        for m in self.models:
            if m.trainable:
                try:
                    m.fit(hist, anchor)
                    self.errors.pop(f"fit:{m.name}", None)
                except Exception as exc:  # noqa: BLE001
                    self.errors[f"fit:{m.name}"] = str(exc)
        self.anchor = anchor

    def forecast(self, hist: History, target: date) -> dict[str, np.ndarray]:
        """Forecast ``target`` from ``hist`` (which must be cut at ``target - 1``)."""
        issue = target - timedelta(days=1)
        anchor = refit_anchor(issue)
        if anchor != self.anchor:
            self._refit(hist.until(anchor), anchor)
        out: dict[str, np.ndarray] = {}
        for m in self.models:
            if m.trainable and f"fit:{m.name}" in self.errors:
                continue
            try:
                out[m.name] = project(m.predict(hist, target), target)
            except Exception as exc:  # noqa: BLE001
                self.errors[f"{target}:{m.name}"] = str(exc)
        if all(k in out for k in EW3_MEMBERS):
            out["ew3"] = np.mean([out[k] for k in EW3_MEMBERS], axis=0)
        return {k: out[k] for k in MODEL_ORDER if k in out}
