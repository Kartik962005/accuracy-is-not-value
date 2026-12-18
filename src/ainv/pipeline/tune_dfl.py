"""Choose lambda and the learning rate for DFL-V3 and DFL-V4 on the validation window only.

Grid (spec section 4): lambda in {0.1, 1}, learning rate in {3e-4, 1e-3, 3e-3}. For each model
and setting, a walk-forward over the validation days (1 Jan - 30 Jun 2026) refits every 28 days
with seed 0 and records each day's regret. The setting with the lowest mean validation regret is
written to ``configs/dfl.yaml`` (to be locked in preregistration #2); the full grid goes to
``scores/retrospective/dfl_tuning.csv``.

    python -m ainv.pipeline.tune_dfl
"""

from __future__ import annotations

import itertools
import sys
import time
from datetime import date, timedelta

import pandas as pd
import yaml

from ainv.battery.lp import BatteryParams
from ainv.battery.simulate import value_of_forecast
from ainv.config import CONFIG_DIR, REPO_ROOT, data_dir
from ainv.data.calendar import fill_slot_gaps
from ainv.features.history import History
from ainv.models.dfl import DFLV3, DFLV4, DFLSettings
from ainv.models.projection import project
from ainv.models.registry import refit_anchor_28

VALIDATION = (date(2026, 1, 1), date(2026, 6, 30))
LAMBDAS = (0.1, 1.0)
LRS = (3e-4, 1e-3, 3e-3)


def walk_forward(cls, settings: DFLSettings, full: History, start: date, end: date) -> list[float]:
    """Daily regrets of one model/setting over [start, end] with 28-day refits."""
    params = BatteryParams.from_config("primary")
    model, anchor, regrets = None, None, []
    day = start
    while day <= end:
        actual = full.price_row(day)
        a = refit_anchor_28(day - timedelta(days=1))
        if a != anchor:
            model = cls(settings=settings, params=params)
            model.fit(full.until(a), a)
            anchor = a
        if actual is not None and not pd.isna(actual).any():
            f = project(model.predict(full.until(day - timedelta(days=1)), day), day)
            _, val = value_of_forecast(f, fill_slot_gaps(actual), params)
            regrets.append(val.regret)
        day += timedelta(days=1)
    return regrets


def main() -> int:
    now = pd.Timestamp.now(tz="UTC")
    full = History.load(data_dir(), "DE_LU", now, VALIDATION[1], allow_historical=True)
    rows = []
    for cls, lam, lr in itertools.product((DFLV3, DFLV4), LAMBDAS, LRS):
        t0 = time.time()
        s = DFLSettings(lam=lam, lr=lr, seeds=(0,))
        regrets = walk_forward(cls, s, full, *VALIDATION)
        rows.append({"model": cls.name, "lambda": lam, "lr": lr, "days": len(regrets),
                     "mean_regret_eur": sum(regrets) / len(regrets)})
        print(f"[tune] {cls.name} lambda={lam} lr={lr}: mean regret "
              f"{rows[-1]['mean_regret_eur']:.1f} EUR/day ({time.time() - t0:.0f}s)")
    grid = pd.DataFrame(rows)
    out = REPO_ROOT / "scores" / "retrospective" / "dfl_tuning.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    grid.to_csv(out, index=False, lineterminator="\n", float_format="%.4f")
    best = grid.loc[grid.groupby("model")["mean_regret_eur"].idxmin()]
    cfg = {r.model: {"lambda": float(r["lambda"]), "lr": float(r.lr),
                     "validation_mean_regret_eur": round(float(r.mean_regret_eur), 2)}
           for _, r in best.iterrows()}
    cfg["_note"] = (f"Chosen on validation {VALIDATION[0]}..{VALIDATION[1]} only "
                    f"(seed 0, 28-day refits, {date.today()}). Lock in preregistration #2.")
    with open(CONFIG_DIR / "dfl.yaml", "w", encoding="utf-8", newline="\n") as f:
        yaml.safe_dump(cfg, f, sort_keys=True)
    print(best.to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
