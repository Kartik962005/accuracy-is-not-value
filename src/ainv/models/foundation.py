"""Zero-shot foundation models (models 8-10): Chronos-2, Chronos-2 with covariates, TimesFM 2.5.

Each model sees a fixed context of the last 28 days of prices (28 x 96 = 2,688 slot values,
oldest first, the spring gap filled by interpolation) and forecasts the next 96 slots. Nothing
is trained: the published weights are used as they are, at a pinned Hugging Face revision
(``configs/models.yaml``), on CPU. Missing context days (incomplete data) are filled from the
same weekday one week earlier; if that is missing too, the model is skipped for the day.

Chronos-2 with covariates also receives the day-ahead load and wind+solar forecasts for the
context days (``past_covariates``) and for the target day (``future_covariates``).

TimesFM's default ``infer_is_positive=True`` would treat prices as non-negative; German prices
go negative, so it is switched off.
"""

from __future__ import annotations

from datetime import date, timedelta
from functools import cache

import numpy as np

from ainv.config import load_config
from ainv.data.calendar import N_SLOTS, fill_slot_gaps
from ainv.features.history import History
from ainv.models.base import Forecaster

CONTEXT_DAYS = 28


def revision(name: str) -> tuple[str, str]:
    """(Hugging Face repo, pinned commit) of a foundation model from ``configs/models.yaml``."""
    m = load_config("models")["models"][name]
    return m["hf_repo"], m["hf_revision"]


def _matrix_window(mat, end_day: date, days: int) -> np.ndarray | None:
    """Rows for the ``days`` days ending at ``end_day`` as one flat series (oldest first)."""
    rows = []
    for k in range(days - 1, -1, -1):
        d = end_day - timedelta(days=k)
        if d in mat.index:
            rows.append(fill_slot_gaps(mat.loc[d].to_numpy(float)))
        elif d - timedelta(days=7) in mat.index:
            rows.append(fill_slot_gaps(mat.loc[d - timedelta(days=7)].to_numpy(float)))
        else:
            return None
    out = np.concatenate(rows)
    return None if np.isnan(out).any() else out


def price_context(hist: History, target: date, days: int = CONTEXT_DAYS) -> np.ndarray | None:
    """The last ``days`` days of slot prices before ``target`` (length days * 96)."""
    return _matrix_window(hist.price, target - timedelta(days=1), days)


def covariate_context(hist: History, target: date,
                      days: int = CONTEXT_DAYS) -> tuple[dict, dict] | None:
    """Past (context days) and future (target day) load and wind+solar forecasts."""
    if any(k not in hist.fund for k in ("load_fc", "solar_fc", "wind_on_fc", "wind_off_fc")):
        return None
    res = hist.fund["solar_fc"] + hist.fund["wind_on_fc"] + hist.fund["wind_off_fc"]
    covs = {"load_fc": hist.fund["load_fc"], "res_fc": res.dropna(how="all")}
    past, future = {}, {}
    for name, mat in covs.items():
        p = _matrix_window(mat, target - timedelta(days=1), days)
        f = _matrix_window(mat, target, 1)
        if p is None or f is None:
            return None
        past[name], future[name] = p, f
    return past, future


@cache
def _chronos_pipeline():
    import torch
    from chronos import Chronos2Pipeline

    repo, rev = revision("chronos2")
    torch.manual_seed(0)
    return Chronos2Pipeline.from_pretrained(repo, revision=rev, device_map="cpu",
                                            dtype=torch.float32)


@cache
def _timesfm_model():
    import timesfm
    import torch

    repo, rev = revision("timesfm25")
    torch.manual_seed(0)
    model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(repo, revision=rev)
    model.compile(timesfm.ForecastConfig(
        max_context=CONTEXT_DAYS * N_SLOTS, max_horizon=128, normalize_inputs=True,
        use_continuous_quantile_head=True, force_flip_invariance=True,
        infer_is_positive=False, fix_quantile_crossing=True))
    return model


def _chronos_median(pipe, item: dict) -> np.ndarray:
    import torch

    with torch.no_grad():
        quantiles, _ = pipe.predict_quantiles([item], prediction_length=N_SLOTS,
                                              quantile_levels=[0.5])
    return np.asarray(quantiles[0][0, :, 0], dtype=float)


class Chronos2(Forecaster):
    """Chronos-2 zero-shot on 28 days of price history (median forecast)."""

    name = "chronos2"

    def predict(self, hist: History, target: date) -> np.ndarray:
        ctx = price_context(hist, target)
        if ctx is None:
            raise ValueError(f"chronos2: incomplete 28-day context for {target}")
        return _chronos_median(_chronos_pipeline(), {"target": ctx})


class Chronos2Covariates(Forecaster):
    """Chronos-2 with load and wind+solar forecasts as known covariates."""

    name = "chronos2_cov"

    def predict(self, hist: History, target: date) -> np.ndarray:
        ctx = price_context(hist, target)
        cov = covariate_context(hist, target)
        if ctx is None or cov is None:
            raise ValueError(f"chronos2_cov: incomplete context or covariates for {target}")
        past, future = cov
        return _chronos_median(_chronos_pipeline(), {"target": ctx, "past_covariates": past,
                                                     "future_covariates": future})


class TimesFM25(Forecaster):
    """TimesFM 2.5 (200M) zero-shot on 28 days of price history (point forecast)."""

    name = "timesfm25"

    def predict(self, hist: History, target: date) -> np.ndarray:
        import torch

        ctx = price_context(hist, target)
        if ctx is None:
            raise ValueError(f"timesfm25: incomplete 28-day context for {target}")
        with torch.no_grad():
            point, _ = _timesfm_model().forecast(horizon=N_SLOTS, inputs=[ctx])
        return np.asarray(point[0][:N_SLOTS], dtype=float)
