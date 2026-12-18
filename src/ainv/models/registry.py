"""Run all models for a target day, with each model refitted on its own schedule.

``Ensemble.forecast(hist, target)`` returns ``{model_name: 96 projected slot prices}`` for every
model that could produce a forecast. EW3 is the equal-weight mean of the projected OLS, HistGB
and LEAR forecasts (only when all three exist). Models that fail are skipped and reported in
``errors`` so a missing model is logged, never silently filled.

Refits: statistical models every 7 days (anchor = latest Sunday on or before the issue day),
NHITS and the decision-focused models every 28 days (anchor counted from ``EPOCH_28``).
Foundation models are never trained.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from datetime import date, timedelta

import numpy as np

from ainv.features.history import History
from ainv.models.base import Forecaster, refit_anchor
from ainv.models.projection import project

EW3_MEMBERS = ("ols", "histgb", "lear")
MODEL_ORDER = ("naive_d1", "naive_week", "ols", "histgb", "lear", "ew3", "histgb_fund",
               "chronos2", "chronos2_cov", "timesfm25", "nhits", "dfl_v3", "dfl_v4")
STATISTICAL = ("naive_d1", "naive_week", "ols", "histgb", "lear", "histgb_fund")
EPOCH_28 = date(2025, 12, 28)


def refit_anchor_28(issue_day: date) -> date:
    """Latest 28-day refit date (counted from a fixed Sunday) on or before ``issue_day``."""
    return EPOCH_28 + timedelta(days=28 * ((issue_day - EPOCH_28).days // 28))


def models_from_env() -> list[str] | None:
    """Model names from ``AINV_MODELS`` (comma-separated; ``statistical`` = models 1-7).

    Unset means all models. Used by tests and quick local runs; production leaves it unset.
    """
    raw = os.environ.get("AINV_MODELS", "").strip()
    if not raw:
        return None
    if raw == "statistical":
        return list(STATISTICAL)
    return [x.strip() for x in raw.split(",") if x.strip()]


def make_model(name: str) -> Forecaster:
    """Instantiate a model by name (heavy libraries are imported only when needed)."""
    if name in ("naive_d1", "naive_week"):
        from ainv.models.naive import NaiveD1, NaiveWeek
        return {"naive_d1": NaiveD1, "naive_week": NaiveWeek}[name]()
    if name == "ols":
        from ainv.models.ols import OLS
        return OLS()
    if name in ("histgb", "histgb_fund"):
        from ainv.models.histgb import HistGB, HistGBFundamentals
        return {"histgb": HistGB, "histgb_fund": HistGBFundamentals}[name]()
    if name == "lear":
        from ainv.models.lear import LEAR
        return LEAR()
    if name in ("chronos2", "chronos2_cov", "timesfm25"):
        from ainv.models.foundation import Chronos2, Chronos2Covariates, TimesFM25
        return {"chronos2": Chronos2, "chronos2_cov": Chronos2Covariates,
                "timesfm25": TimesFM25}[name]()
    if name == "nhits":
        from ainv.models.nhits import NHITS
        return NHITS()
    if name in ("dfl_v3", "dfl_v4"):
        from ainv.models.dfl import DFLV3, DFLV4
        return {"dfl_v3": DFLV3, "dfl_v4": DFLV4}[name]()
    raise KeyError(name)


class Ensemble:
    """Holds the models and refits each trainable one when its refit anchor changes."""

    def __init__(self, models: Iterable[str] | None = None) -> None:
        models = models if models is not None else models_from_env()
        names = [m for m in MODEL_ORDER if m != "ew3"] if models is None else list(models)
        self.models = [make_model(n) for n in names if n != "ew3"]
        self.anchors: dict[str, date] = {}
        self.errors: dict[str, str] = {}

    def _anchor(self, m: Forecaster, issue: date) -> date:
        return refit_anchor_28(issue) if getattr(m, "refit_days", 7) == 28 else refit_anchor(issue)

    def forecast(self, hist: History, target: date) -> dict[str, np.ndarray]:
        """Forecast ``target`` from ``hist`` (which must be cut at ``target - 1``)."""
        issue = target - timedelta(days=1)
        out: dict[str, np.ndarray] = {}
        for m in self.models:
            if m.trainable:
                anchor = self._anchor(m, issue)
                if self.anchors.get(m.name) != anchor:
                    try:
                        m.fit(hist.until(anchor), anchor)
                        self.errors.pop(f"fit:{m.name}", None)
                    except Exception as exc:  # noqa: BLE001
                        self.errors[f"fit:{m.name}"] = str(exc)
                    self.anchors[m.name] = anchor
                if f"fit:{m.name}" in self.errors:
                    continue
            try:
                out[m.name] = project(m.predict(hist, target), target)
            except Exception as exc:  # noqa: BLE001
                self.errors[f"{target}:{m.name}"] = str(exc)
        if all(k in out for k in EW3_MEMBERS):
            out["ew3"] = np.mean([out[k] for k in EW3_MEMBERS], axis=0)
        return {k: out[k] for k in MODEL_ORDER if k in out}
