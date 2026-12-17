"""Battery LP: hand-solved toy, flat prices, oracle bound, limits, LP vs MILP, clock change."""

import math

import numpy as np
import pytest

from ainv.battery.lp import BatteryParams, _solve_milp, lp_threshold, optimise, profit
from ainv.battery.simulate import capture, value_of_forecast

P = BatteryParams.from_config("primary")


def test_lp_toy():
    """4 slots, prices 10/50/10/50, no costs, eta = 0.85 round trip.

    Each cycle: charge 1 MW for 0.25 h at 10 (cost 2.5), store 0.25*sqrt(.85), discharge
    0.85 MW for 0.25 h at 50 (revenue 10.625). Two cycles = 2 * 8.125 = 16.25 EUR.
    """
    p = BatteryParams(omega_b=0.0, omega_s=0.0)
    s = optimise(np.array([10.0, 50.0, 10.0, 50.0]), p)
    assert s.objective == pytest.approx(16.25, abs=1e-6)
    assert s.charge == pytest.approx([1, 0, 1, 0], abs=1e-6)
    assert s.discharge == pytest.approx([0, 0.85, 0, 0.85], abs=1e-6)


def test_lp_flat():
    s = optimise(np.full(96, 80.0), P)
    assert np.allclose(s.charge, 0) and np.allclose(s.discharge, 0) and s.objective == 0


def test_limits_and_oracle_bound():
    rng = np.random.default_rng(0)
    for _ in range(20):
        actual = rng.normal(80, 60, 96)
        forecast = actual + rng.normal(0, 40, 96)
        sched, val = value_of_forecast(forecast, actual, P)
        assert val.oracle >= val.realised - 1e-6
        assert (sched.charge >= -1e-9).all() and (sched.charge <= P.power_mw + 1e-9).all()
        assert (sched.discharge >= -1e-9).all() and (sched.discharge <= P.power_mw + 1e-9).all()
        assert (sched.soc >= -1e-9).all() and (sched.soc <= P.energy_mwh + 1e-9).all()
        assert abs(sched.soc[-1]) < 1e-9


def test_lp_vs_milp_agree_without_simultaneous():
    rng = np.random.default_rng(1)
    prices = rng.normal(90, 40, 96)
    lp = optimise(prices, P)
    assert not lp.used_milp
    assert _solve_milp(prices, P).objective == pytest.approx(lp.objective, abs=1e-5)


def test_milp_fallback_on_deep_negative_prices():
    thr = lp_threshold(P)
    assert thr < 0
    prices = np.concatenate([np.full(40, 100.0), np.full(16, thr - 300), np.full(40, 100.0)])
    s = optimise(prices, P)
    assert not ((s.charge > 1e-6) & (s.discharge > 1e-6)).any()


def test_clock_change_lengths():
    for h in (92, 100):
        s = optimise(np.sin(np.arange(h) / 8) * 50 + 60, P)
        assert len(s.charge) == h and abs(s.soc[-1]) < 1e-9


def test_costs_and_capture():
    assert P.omega_b == pytest.approx((0.5 * 1062.5 + 20) / 98.5785)
    assert P.eta_c == pytest.approx(math.sqrt(0.85))
    assert capture(np.array([1.0, 3.0]), np.array([2.0, 6.0])) == 0.5
    assert profit(np.ones(4), np.zeros(4), np.zeros(4), P) == 0
