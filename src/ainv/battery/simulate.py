"""Turn a forecast into money: schedule on the forecast, pay at actual prices, compare to oracle.

- Schedule: optimise on the forecast.
- Realised profit: that schedule valued at the actual prices.
- Oracle profit: optimise on the actual prices (perfect foresight).
- Regret = oracle - realised (>= 0).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ainv.battery.lp import BatteryParams, Schedule, optimise, profit


@dataclass
class DayValue:
    """Value of one forecast on one day, in EUR."""

    realised: float
    oracle: float
    regret: float
    used_milp: bool


def value_of_forecast(forecast: np.ndarray, actual: np.ndarray, p: BatteryParams,
                      oracle: Schedule | None = None) -> tuple[Schedule, DayValue]:
    """Return the forecast's schedule and its realised/oracle/regret values for one day."""
    sched = optimise(forecast, p)
    orc = oracle if oracle is not None else optimise(actual, p)
    realised = profit(actual, sched.charge, sched.discharge, p)
    return sched, DayValue(realised, orc.objective, orc.objective - realised,
                           sched.used_milp or orc.used_milp)


def capture(realised: np.ndarray, oracle: np.ndarray) -> float:
    """Capture over a window: sum(realised) / sum(oracle) (ratio of sums, not mean of ratios)."""
    total = float(np.sum(oracle))
    return float(np.sum(realised)) / total if total else float("nan")


def annualised_regret(daily_regret: np.ndarray, power_mw: float = 1.0) -> float:
    """Mean daily regret x 365 / P, in EUR per MW-year."""
    return float(np.mean(daily_regret)) * 365.0 / power_mw
