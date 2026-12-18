"""Battery arbitrage LP with a MILP fallback (spec section 3).

Variables per quarter-hour t = 1..H: charge c_t and discharge d_t (MW), state of charge x_t (MWh).

    maximise  J(pi, z) = D * sum_t pi_t (d_t - c_t) - D * sum_t (w_s d_t + w_b c_t)
    s.t.      x_t = x_{t-1} + D (eta_c c_t - d_t / eta_d),  x_0 = x_H = 0
              0 <= c_t, d_t <= P,  0 <= x_t <= B

``linprog`` minimises, so the cost vector is D (pi + w_b) for charges, -D (pi - w_s) for
discharges and 0 for states of charge. If the LP charges and discharges in the same
quarter-hour (possible when prices are very negative), the day is re-solved as a MILP with a
binary u_t: c_t <= P u_t, d_t <= P (1 - u_t).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp
from scipy.optimize import Bounds, LinearConstraint, linprog, milp

from ainv.config import load_config

TOL = 1e-6


@dataclass(frozen=True)
class BatteryParams:
    """Battery and market-cost parameters. Units: MW, MWh, EUR/MWh, hours."""

    power_mw: float = 1.0
    energy_mwh: float = 4.0
    eta_c: float = math.sqrt(0.85)
    eta_d: float = math.sqrt(0.85)
    omega_b: float = 0.0
    omega_s: float = 0.0
    delta_h: float = 0.25

    @classmethod
    def from_config(cls, kind: str = "primary") -> BatteryParams:
        """Build parameters from ``configs/battery.yaml`` (``primary`` or ``secondary``)."""
        cfg = load_config("battery")
        b, costs = cfg[kind], cfg["costs"]
        eta = math.sqrt(b["round_trip_efficiency"])
        rate = costs["inr_per_eur"]
        wear = costs["wear_inr_per_mwh_cycled"]
        fee = costs["fee_inr_per_mwh_per_side"]
        omega_b = (costs["wear_split"]["buy"] * wear + fee) / rate
        omega_s = (costs["wear_split"]["sell"] * wear + fee) / rate
        return cls(b["power_mw"], b["energy_mwh"], eta, eta, omega_b, omega_s, cfg["delta_hours"])


@dataclass
class Schedule:
    """Result of one optimisation: arrays of length H plus the objective at the given prices."""

    charge: np.ndarray
    discharge: np.ndarray
    soc: np.ndarray
    objective: float
    used_milp: bool

    @property
    def net(self) -> np.ndarray:
        """q(z) = d - c, net discharge in MW."""
        return self.discharge - self.charge


def profit(prices: np.ndarray, charge: np.ndarray, discharge: np.ndarray,
           p: BatteryParams) -> float:
    """J(pi, z): money earned by a schedule at the given prices, in EUR."""
    prices = np.asarray(prices, float)
    return float(p.delta_h * (prices @ (discharge - charge))
                 - p.delta_h * (p.omega_s * discharge.sum() + p.omega_b * charge.sum()))


def lp_threshold(p: BatteryParams) -> float:
    """Price below which charging and discharging at once can pay (EUR/MWh).

    Running c = P and d = eta_c eta_d P together leaves the state of charge unchanged and earns
    D P [pi (eta - 1) - w_b - eta w_s], eta = eta_c eta_d. That is positive only when
    pi < -(w_b + eta w_s) / (1 - eta). Above this price the LP never does both at once.
    """
    eta = p.eta_c * p.eta_d
    if eta >= 1:
        return -math.inf
    return -(p.omega_b + eta * p.omega_s) / (1 - eta)


def _matrices(h: int, p: BatteryParams):
    eye = sp.identity(h, format="csr")
    shift = sp.eye(h, k=-1, format="csr")
    a_eq = sp.hstack([-p.delta_h * p.eta_c * eye, (p.delta_h / p.eta_d) * eye, eye - shift],
                     format="csr")
    lb = np.zeros(3 * h)
    ub = np.concatenate([np.full(h, p.power_mw), np.full(h, p.power_mw),
                         np.full(h, p.energy_mwh)])
    ub[3 * h - 1] = 0.0
    return a_eq, lb, ub


def _cost(prices: np.ndarray, p: BatteryParams) -> np.ndarray:
    h = len(prices)
    return np.concatenate([p.delta_h * (prices + p.omega_b), -p.delta_h * (prices - p.omega_s),
                           np.zeros(h)])


def _solve_milp(prices: np.ndarray, p: BatteryParams) -> Schedule:
    h = len(prices)
    a_eq, lb, ub = _matrices(h, p)
    a_eq = sp.hstack([a_eq, sp.csr_matrix((h, h))], format="csr")
    eye = sp.identity(h, format="csr")
    zero = sp.csr_matrix((h, h))
    a_c = sp.hstack([eye, zero, zero, -p.power_mw * eye], format="csr")
    a_d = sp.hstack([zero, eye, zero, p.power_mw * eye], format="csr")
    cons = [LinearConstraint(a_eq, 0, 0), LinearConstraint(a_c, -np.inf, 0),
            LinearConstraint(a_d, -np.inf, p.power_mw)]
    cost = np.concatenate([_cost(prices, p), np.zeros(h)])
    integrality = np.concatenate([np.zeros(3 * h), np.ones(h)])
    bounds = Bounds(np.concatenate([lb, np.zeros(h)]), np.concatenate([ub, np.ones(h)]))
    res = milp(cost, constraints=cons, integrality=integrality, bounds=bounds)
    if not res.success:
        raise RuntimeError(f"battery MILP failed: {res.message}")
    x = res.x
    c, d, s = x[:h], x[h:2 * h], x[2 * h:3 * h]
    return Schedule(c, d, s, profit(prices, c, d, p), True)


def optimise(prices: np.ndarray, p: BatteryParams, allow_milp: bool = True) -> Schedule:
    """Return the profit-maximising schedule for a price vector of length H (92, 96 or 100).

    ``allow_milp=False`` returns the pure LP solution even if it charges and discharges at once
    (used inside SPO+ training, whose maths relies on the convex LP).
    """
    prices = np.asarray(prices, dtype=float)
    if np.isnan(prices).any():
        raise ValueError("prices contain NaN")
    h = len(prices)
    a_eq, lb, ub = _matrices(h, p)
    res = linprog(_cost(prices, p), A_eq=a_eq, b_eq=np.zeros(h),
                  bounds=list(zip(lb, ub, strict=True)), method="highs")
    if res.status != 0:
        raise RuntimeError(f"battery LP failed: {res.message}")
    c, d, s = res.x[:h], res.x[h:2 * h], res.x[2 * h:]
    if allow_milp and ((c > TOL) & (d > TOL)).any():
        return _solve_milp(prices, p)
    c = np.where(c < TOL, 0.0, c)
    d = np.where(d < TOL, 0.0, d)
    return Schedule(c, d, s, profit(prices, c, d, p), False)
