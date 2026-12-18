"""Decision-focused models DFL-V3 and DFL-V4 trained with anchored SPO+ (spec section 4).

A normal model learns to be close to the price; these learn to make the battery earn more.

SPO+ loss (profit form, Mukherjee & Panda 2026), for a forecast p_hat and actual prices p:
    l(p_hat, p) = Pi*(2 p_hat - p) - 2 J(p_hat, z*) + Pi*(p)
where Pi*(x) is the oracle profit at prices x, z* the oracle schedule at the actual prices and
J(x, z) = D x.q(z) - costs(z) with q = d - c. Subgradient: 2 D (q(z~) - q(z*)), with z~ the
best schedule at 2 p_hat - p. The loss is 0 when p_hat = p and never negative.

Anchoring and projection (their Algorithm 1): the network outputs raw slot prices u; they are
re-centred so the daily mean equals L-hat (the OLS level forecast), then clipped to the price
limits. Total loss = SPO+ + (lambda / H) ||p_hat - p||^2. Anchor and clip are PyTorch ops, so
autograd zeroes the gradient on clipped slots and removes its mean (the level is fixed).

- DFL-V3: linear map from features to 96 slots.
- DFL-V4: one hidden layer of 32 ReLU units, pre-trained on squared error, then SPO+.
Features per target day: same-slot prices of days t-1, t-2, t-7 (scaled) and weekday dummies.
Training: Adam, batches of 16 days, 150 steps per refit, refit every 28 days on all past days.
lambda and the learning rate are chosen on the validation window (``tune_dfl``); the forecast is
the mean over three seeds.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import torch

from ainv.battery.lp import BatteryParams, optimise, profit
from ainv.config import load_config, price_limits
from ainv.data.calendar import N_SLOTS
from ainv.features.history import History
from ainv.models.base import Forecaster, lag_row, training_days
from ainv.models.ols import OLS

LAGS = (1, 2, 7)
N_FEATURES = len(LAGS) * N_SLOTS + 7


# --------------------------------------------------------------------------------------- SPO+
def spo_plus(p_hat: np.ndarray, p: np.ndarray, c_star: np.ndarray, d_star: np.ndarray,
             oracle_profit: float, params: BatteryParams) -> tuple[float, np.ndarray]:
    """SPO+ loss and subgradient for one day (NumPy); (c*, d*) is the oracle schedule."""
    tilde = optimise(2 * p_hat - p, params, allow_milp=False)
    j_hat_star = profit(p_hat, c_star, d_star, params)
    loss = tilde.objective - 2 * j_hat_star + oracle_profit
    grad = 2 * params.delta_h * (tilde.net - (d_star - c_star))
    return float(loss), grad


class SPOPlusFunction(torch.autograd.Function):
    """Batch SPO+ for autograd: forward gives the mean loss, backward the subgradient."""

    @staticmethod
    def forward(ctx, p_hat, p, c_star, d_star, oracle_profit, params):  # noqa: D102
        losses, grads = [], []
        ph = p_hat.detach().cpu().numpy()
        for i in range(ph.shape[0]):
            loss, g = spo_plus(ph[i], p[i], c_star[i], d_star[i], float(oracle_profit[i]),
                               params)
            losses.append(loss)
            grads.append(g)
        ctx.save_for_backward(torch.tensor(np.array(grads), dtype=p_hat.dtype))
        return torch.tensor(float(np.mean(losses)), dtype=p_hat.dtype)

    @staticmethod
    def backward(ctx, grad_output):  # noqa: D102
        (grads,) = ctx.saved_tensors
        return grad_output * grads / grads.shape[0], None, None, None, None, None


def anchor_and_project(u: torch.Tensor, level: torch.Tensor, floor: float,
                       cap: float) -> torch.Tensor:
    """u - mean(u) + L-hat, then clip to [floor, cap] (row-wise for a batch)."""
    anchored = u - u.mean(dim=1, keepdim=True) + level[:, None]
    return torch.clamp(anchored, floor, cap)


# ------------------------------------------------------------------------------- the networks
@dataclass(frozen=True)
class DFLSettings:
    """Training settings; lambda and lr come from validation tuning (configs/dfl.yaml)."""

    lam: float = 1.0
    lr: float = 1e-3
    steps: int = 150
    batch_days: int = 16
    seeds: tuple[int, ...] = (0, 1, 2)
    pretrain_steps: int = 150

    @classmethod
    def from_config(cls, name: str) -> DFLSettings:
        try:
            cfg = load_config("dfl")[name]
        except (FileNotFoundError, KeyError):
            return cls()
        return cls(lam=cfg["lambda"], lr=cfg["lr"])


def _network(hidden: int | None) -> torch.nn.Module:
    if hidden is None:
        return torch.nn.Linear(N_FEATURES, N_SLOTS)
    return torch.nn.Sequential(torch.nn.Linear(N_FEATURES, hidden), torch.nn.ReLU(),
                               torch.nn.Linear(hidden, N_SLOTS))


@dataclass
class TrainingSet:
    x: np.ndarray        # (days, N_FEATURES) scaled features
    p: np.ndarray        # (days, 96) actual slot prices
    level: np.ndarray    # (days,) OLS daily level L-hat
    c_star: np.ndarray   # (days, 96) oracle charge (MW)
    d_star: np.ndarray   # (days, 96) oracle discharge (MW)
    oracle: np.ndarray   # (days,) oracle profit Pi*(p)


class DFLModel(Forecaster):
    """Anchored, projected decision-focused forecaster (V3 linear, V4 MLP)."""

    name = "dfl"
    trainable = True
    refit_days = 28
    hidden: int | None = None

    def __init__(self, settings: DFLSettings | None = None,
                 params: BatteryParams | None = None) -> None:
        self.settings = settings or DFLSettings.from_config(self.name)
        self.params = params or BatteryParams.from_config("primary")
        self.ols = OLS()
        self.nets: list[torch.nn.Module] = []
        self.scale = 100.0
        self.center = 0.0
        self.log: list[dict] = []

    # features ------------------------------------------------------------------------------
    def _x(self, hist: History, target: date) -> np.ndarray | None:
        rows = [lag_row(hist, target, k) for k in LAGS]
        if any(r is None for r in rows):
            return None
        dow = np.zeros(7)
        dow[target.weekday()] = 1.0
        return np.concatenate([(r - self.center) / self.scale for r in rows] + [dow])

    def build_training_set(self, hist: History, train_end: date) -> TrainingSet:
        """Features, actual prices, OLS levels, oracle schedules and profits for past days."""
        days = training_days(hist, train_end)
        prices = hist.price.loc[days].to_numpy(float)
        self.center = float(np.nanmedian(prices))
        self.scale = float(np.nanstd(prices)) or 1.0
        self.ols.fit(hist, train_end)
        xs, ps, levels, cs, ds, ors = [], [], [], [], [], []
        for t in days:
            x = self._x(hist, t)
            p = hist.price.loc[t].to_numpy(float)
            if x is None or np.isnan(p).any():
                continue
            orc = optimise(p, self.params, allow_milp=False)
            xs.append(x)
            ps.append(p)
            levels.append(self.ols.level(hist, t))
            cs.append(orc.charge)
            ds.append(orc.discharge)
            ors.append(orc.objective)
        if len(xs) < 30:
            raise ValueError(f"{self.name}: fewer than 30 training days")
        return TrainingSet(np.array(xs), np.array(ps), np.array(levels), np.array(cs),
                           np.array(ds), np.array(ors))

    # training ------------------------------------------------------------------------------
    def _train_one(self, ts: TrainingSet, seed: int) -> torch.nn.Module:
        s = self.settings
        torch.manual_seed(seed)
        rng = np.random.default_rng(seed)
        net = _network(self.hidden)
        floor, cap = price_limits()
        x = torch.tensor(ts.x, dtype=torch.float64)
        p_t = torch.tensor(ts.p, dtype=torch.float64)
        lvl = torch.tensor(ts.level, dtype=torch.float64)
        net = net.double()
        n = len(ts.x)
        if self.hidden is not None and s.pretrain_steps:
            opt = torch.optim.Adam(net.parameters(), lr=s.lr)
            for _ in range(s.pretrain_steps):
                idx = rng.choice(n, size=min(s.batch_days, n), replace=False)
                p_hat = anchor_and_project(net(x[idx]) * self.scale + self.center, lvl[idx],
                                           floor, cap)
                loss = torch.mean((p_hat - p_t[idx]) ** 2)
                opt.zero_grad()
                loss.backward()
                opt.step()
        opt = torch.optim.Adam(net.parameters(), lr=s.lr)
        for step in range(s.steps):
            idx = rng.choice(n, size=min(s.batch_days, n), replace=False)
            u = net(x[idx]) * self.scale + self.center
            p_hat = anchor_and_project(u, lvl[idx], floor, cap)
            spo = SPOPlusFunction.apply(p_hat, ts.p[idx], ts.c_star[idx], ts.d_star[idx],
                                        ts.oracle[idx], self.params)
            mse = s.lam / N_SLOTS * torch.sum((p_hat - p_t[idx]) ** 2, dim=1).mean()
            loss = spo + mse
            opt.zero_grad()
            loss.backward()
            opt.step()
            if step % 50 == 0 or step == s.steps - 1:
                self.log.append({"seed": seed, "step": step, "spo": float(spo.detach()),
                                 "mse_term": float(mse.detach())})
        return net

    def fit(self, hist: History, train_end: date) -> None:
        ts = self.build_training_set(hist, train_end)
        self.log = []
        self.nets = [self._train_one(ts, seed) for seed in self.settings.seeds]

    def predict(self, hist: History, target: date) -> np.ndarray:
        x = self._x(hist, target)
        if not self.nets or x is None:
            raise ValueError(f"{self.name}: cannot predict {target}")
        floor, cap = price_limits(target)
        level = torch.tensor([self.ols.level(hist, target)], dtype=torch.float64)
        xt = torch.tensor(x[None, :], dtype=torch.float64)
        with torch.no_grad():
            outs = [anchor_and_project(net(xt) * self.scale + self.center, level, floor, cap)
                    for net in self.nets]
        return torch.stack(outs).mean(0)[0].numpy()


class DFLV3(DFLModel):
    """Linear decision-focused model (model 12)."""

    name = "dfl_v3"
    hidden = None


class DFLV4(DFLModel):
    """One-hidden-layer MLP (32 units), MSE pre-train then SPO+ (model 13)."""

    name = "dfl_v4"
    hidden = 32
