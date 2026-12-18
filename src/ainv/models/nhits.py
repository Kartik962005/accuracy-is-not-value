"""NHITS (model 11), implemented directly in PyTorch.

N-HiTS (Challu et al., 2023) stacks MLP blocks that each look at the input at a different
resolution and forecast a coarse curve that is interpolated to the horizon:

    input: last 7 days of slot prices (672 values), standardised by the window's mean and std
    stack s: MaxPool(kernel k_s) -> MLP(2 x 256, ReLU) -> backcast (672) + n_s forecast knots
             forecast knots are linearly interpolated to 96 slots
             the next stack sees the input minus this stack's backcast
    forecast = sum of the stacks' forecasts, mapped back with the window's mean and std

Settings: pooling kernels (8, 4, 1), knots (4, 8, 96) so the stacks model the daily level, the
intra-day shape and the quarter-hour detail; MAE loss on standardised values; Adam, lr 1e-3,
batches of 32 days, 800 steps; refit every 28 days on all past days.

Implemented here rather than via ``neuralforecast`` because that package requires Ray, which
would add hundreds of MB to every daily run; this is a documented deviation from the spec.
"""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
import torch
import torch.nn.functional as F

from ainv.data.calendar import N_SLOTS, fill_slot_gaps
from ainv.features.history import History
from ainv.models.base import Forecaster, training_days

INPUT_DAYS = 7
INPUT = INPUT_DAYS * N_SLOTS
POOL = (8, 4, 1)
KNOTS = (4, 8, 96)
HIDDEN = 256


class _Block(torch.nn.Module):
    def __init__(self, pool: int, knots: int) -> None:
        super().__init__()
        self.pool = pool
        self.knots = knots
        width = INPUT // pool
        self.mlp = torch.nn.Sequential(
            torch.nn.Linear(width, HIDDEN), torch.nn.ReLU(),
            torch.nn.Linear(HIDDEN, HIDDEN), torch.nn.ReLU(),
            torch.nn.Linear(HIDDEN, INPUT + knots))

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        pooled = F.max_pool1d(x[:, None, :], self.pool, self.pool)[:, 0, :] if self.pool > 1 else x
        h = self.mlp(pooled)
        backcast, knots = h[:, :INPUT], h[:, INPUT:]
        forecast = F.interpolate(knots[:, None, :], size=N_SLOTS, mode="linear",
                                 align_corners=True)[:, 0, :]
        return backcast, forecast


class NHITSNet(torch.nn.Module):
    """Three N-HiTS stacks (one block each) with residual backcasts."""

    def __init__(self) -> None:
        super().__init__()
        self.blocks = torch.nn.ModuleList(_Block(p, k) for p, k in zip(POOL, KNOTS, strict=True))

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        residual, total = x, 0
        for block in self.blocks:
            backcast, forecast = block(residual)
            residual = residual - backcast
            total = total + forecast
        return total


def _window(hist: History, target: date) -> np.ndarray | None:
    rows = []
    for k in range(INPUT_DAYS, 0, -1):
        row = hist.price_row(target - timedelta(days=k))
        if row is None:
            return None
        rows.append(fill_slot_gaps(row))
    return np.concatenate(rows)


def _standardise(x: np.ndarray) -> tuple[np.ndarray, float, float]:
    mu, sd = float(x.mean()), float(x.std()) or 1.0
    return (x - mu) / sd, mu, sd


class NHITS(Forecaster):
    """N-HiTS on the last 7 days of prices."""

    name = "nhits"
    trainable = True
    refit_days = 28

    def __init__(self, steps: int = 800, batch: int = 32, lr: float = 1e-3,
                 seed: int = 0) -> None:
        self.steps, self.batch, self.lr, self.seed = steps, batch, lr, seed
        self.net: NHITSNet | None = None

    def fit(self, hist: History, train_end: date) -> None:
        xs, ys = [], []
        for t in training_days(hist, train_end):
            w = _window(hist, t)
            y = hist.price.loc[t].to_numpy(float)
            if w is None or np.isnan(y).any():
                continue
            ws, mu, sd = _standardise(w)
            xs.append(ws)
            ys.append((y - mu) / sd)
        if len(xs) < 30:
            raise ValueError("nhits: fewer than 30 training days")
        torch.manual_seed(self.seed)
        rng = np.random.default_rng(self.seed)
        x = torch.tensor(np.array(xs), dtype=torch.float32)
        y = torch.tensor(np.array(ys), dtype=torch.float32)
        net = NHITSNet()
        opt = torch.optim.Adam(net.parameters(), lr=self.lr)
        for _ in range(self.steps):
            idx = torch.from_numpy(rng.choice(len(x), size=min(self.batch, len(x)),
                                              replace=False))
            loss = torch.mean(torch.abs(net(x[idx]) - y[idx]))
            opt.zero_grad()
            loss.backward()
            opt.step()
        self.net = net.eval()

    def predict(self, hist: History, target: date) -> np.ndarray:
        w = _window(hist, target)
        if self.net is None or w is None:
            raise ValueError(f"nhits: cannot predict {target}")
        ws, mu, sd = _standardise(w)
        with torch.no_grad():
            out = self.net(torch.tensor(ws[None, :], dtype=torch.float32))[0].numpy()
        return out.astype(float) * sd + mu
