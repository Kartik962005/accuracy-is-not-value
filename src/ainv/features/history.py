"""History available to a forecast, as (delivery day x 96 slot) matrices.

``History.load`` reads every series as of a cutoff. For a forecast issued on day D (target
D+1), prices are cut at the end of day D, so no price of D+1 or later can leak in (the
``test_no_future_prices`` rule); fundamental forecasts are allowed up to the end of D+1 because
they are themselves forecasts published before the gate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from ainv.data.asof import read_asof
from ainv.data.calendar import delivery_bounds, series_to_slot_matrix

FUNDAMENTALS = ("load_fc", "solar_fc", "wind_on_fc", "wind_off_fc")


@dataclass
class History:
    """Slot matrices (index: delivery date, columns 0..95) for prices and fundamentals."""

    price: pd.DataFrame
    fund: dict[str, pd.DataFrame] = field(default_factory=dict)

    @classmethod
    def load(cls, data_dir: Path, zone: str, cutoff_utc: pd.Timestamp, issue_day: date,
             allow_historical: bool = False) -> History:
        """Read all series known before ``cutoff_utc`` for a forecast issued on ``issue_day``."""
        _, price_end = delivery_bounds(issue_day)
        _, fund_end = delivery_bounds(issue_day + timedelta(days=1))
        p = read_asof(data_dir, "price", zone, cutoff_utc, end_utc=price_end,
                      allow_historical=allow_historical)
        price = series_to_slot_matrix(p["ts_utc"], p["value"])
        fund = {}
        for s in FUNDAMENTALS:
            f = read_asof(data_dir, s, zone, cutoff_utc, end_utc=fund_end,
                          allow_historical=allow_historical)
            fund[s] = series_to_slot_matrix(f["ts_utc"], f["value"])
        return cls(price, fund)

    def until(self, issue_day: date) -> History:
        """View of the history as it stood when forecasting ``issue_day + 1`` (for backtests)."""
        price = self.price[self.price.index <= issue_day]
        fund = {k: v[v.index <= issue_day + timedelta(days=1)] for k, v in self.fund.items()}
        return History(price, fund)

    def price_row(self, day: date) -> np.ndarray | None:
        """96 slot prices of ``day`` or None if that day is not in the history."""
        return self.price.loc[day].to_numpy(float) if day in self.price.index else None

    def fundamentals_row(self, day: date) -> dict[str, np.ndarray] | None:
        """96-slot load, solar, wind and residual-load forecasts for ``day`` (None if missing)."""
        out = {}
        for k, m in self.fund.items():
            if day not in m.index:
                return None
            out[k] = m.loc[day].to_numpy(float)
        out["res_fc"] = out["solar_fc"] + out["wind_on_fc"] + out["wind_off_fc"]
        out["residual_load"] = out["load_fc"] - out["res_fc"]
        return out
