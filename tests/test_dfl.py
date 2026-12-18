"""Anchored SPO+: zero at the truth, non-negative, valid subgradient, anchoring, one step helps."""

from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest
import torch

from ainv.battery.lp import BatteryParams, optimise
from ainv.data.calendar import N_SLOTS
from ainv.features.history import History
from ainv.models.dfl import (
    DFLV3,
    DFLV4,
    DFLSettings,
    SPOPlusFunction,
    anchor_and_project,
    spo_plus,
)

P = BatteryParams.from_config("primary")


def _day(seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(N_SLOTS)
    return 90 + 50 * np.sin(2 * np.pi * (t - 30) / N_SLOTS) + rng.normal(0, 10, N_SLOTS)


def _oracle(p):
    o = optimise(p, P, allow_milp=False)
    return o.charge, o.discharge, o.objective


def test_spo_zero():
    """SPO+ is 0 when the forecast equals the actual prices, and never negative."""
    p = _day()
    c, d, obj = _oracle(p)
    loss, grad = spo_plus(p, p, c, d, obj, P)
    assert loss == pytest.approx(0.0, abs=1e-6)
    assert np.allclose(grad, 0, atol=1e-6)
    rng = np.random.default_rng(1)
    for _ in range(25):
        p_hat = p + rng.normal(0, 40, N_SLOTS)
        assert spo_plus(p_hat, p, c, d, obj, P)[0] >= -1e-6


def test_spo_grad():
    """Gradient has the right shape and satisfies the convexity (subgradient) inequality."""
    p = _day()
    c, d, obj = _oracle(p)
    rng = np.random.default_rng(2)
    p_hat = p + rng.normal(0, 30, N_SLOTS)
    loss, g = spo_plus(p_hat, p, c, d, obj, P)
    assert g.shape == (N_SLOTS,)
    for _ in range(20):
        step = rng.normal(0, 20, N_SLOTS)
        assert spo_plus(p_hat + step, p, c, d, obj, P)[0] >= loss + g @ step - 1e-6


def test_autograd_function_and_one_step_lowers_loss():
    p = np.stack([_day(s) for s in range(4)])
    orc = [_oracle(row) for row in p]
    c = np.stack([o[0] for o in orc])
    d = np.stack([o[1] for o in orc])
    obj = np.array([o[2] for o in orc])
    flat = torch.full((4, N_SLOTS), 90.0, dtype=torch.float64, requires_grad=True)
    shape = torch.zeros(N_SLOTS, dtype=torch.float64, requires_grad=True)
    opt = torch.optim.SGD([shape], lr=5.0)
    losses = []
    for _ in range(2):
        p_hat = flat.detach() + shape
        loss = SPOPlusFunction.apply(p_hat, p, c, d, obj, P)
        losses.append(float(loss.detach()))
        opt.zero_grad()
        loss.backward()
        opt.step()
    assert shape.grad.shape == (N_SLOTS,)
    assert losses[1] < losses[0]


def test_projection_anchor_keeps_level_and_masks_clipped():
    u = torch.tensor([[10.0, 20.0, 30.0, 40.0]], requires_grad=True)
    out = anchor_and_project(u, torch.tensor([100.0]), -600.0, 4000.0)
    assert float(out.mean()) == pytest.approx(100.0)
    u2 = torch.tensor([[0.0, 0.0, 0.0, 9000.0]], requires_grad=True)
    out2 = anchor_and_project(u2, torch.tensor([2250.0]), -600.0, 4000.0)
    out2.sum().backward()
    assert float(out2.max()) == 4000.0
    # d(sum of outputs)/du_k = sum over UNclipped j of (1[j=k] - 1/4): slot 3 is clipped, so
    # only slots 0-2 pass gradient, and anchoring subtracts the mean: [1/4, 1/4, 1/4, -3/4].
    assert torch.allclose(u2.grad, torch.tensor([[0.25, 0.25, 0.25, -0.75]]))


def _history(n_days=90, seed=0):
    rng = np.random.default_rng(seed)
    start = date(2026, 1, 1)
    days = [start + timedelta(days=i) for i in range(n_days)]
    t = np.arange(N_SLOTS)
    price = np.array([80 + 10 * np.sin(i / 7) + 40 * np.sin(2 * np.pi * (t - 30 - 4 * (i % 7))
                                                            / N_SLOTS) + rng.normal(0, 5, N_SLOTS)
                      for i in range(n_days)])
    return History(pd.DataFrame(price, index=days), {})


@pytest.mark.parametrize("cls", [DFLV3, DFLV4])
def test_dfl_models_fit_and_predict(cls):
    hist = _history()
    m = cls(settings=DFLSettings(lam=1.0, lr=1e-3, steps=10, seeds=(0,), pretrain_steps=5))
    target = date(2026, 3, 25)
    m.fit(hist.until(date(2026, 3, 22)), date(2026, 3, 22))
    f = m.predict(hist.until(target - timedelta(days=1)), target)
    assert f.shape == (N_SLOTS,) and np.isfinite(f).all()
    assert f.mean() == pytest.approx(m.ols.level(hist.until(target - timedelta(days=1)), target))
