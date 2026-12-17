"""Retrospective walk-forward test on past days (secondary evidence, spec section 5).

For each target day in [start, end], the history is cut at the issue day (target - 1), models
are refitted weekly exactly as in live operation, and each forecast is scored with the same
``score_day`` used live. Inputs come from the backfill (vintage ``historical_latest``), so
fundamentals may include post-gate revisions: results are flagged ``retrospective``.

Writes ``scores/retrospective/daily.csv`` (daily aggregates only).

    python -m ainv.pipeline.backtest --start 2026-01-01 --end 2026-12-15
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import date, timedelta

import pandas as pd

from ainv.battery.lp import BatteryParams
from ainv.config import REPO_ROOT, data_dir
from ainv.data.asof import read_asof
from ainv.data.calendar import delivery_bounds, n_quarter_hours, slots_to_day
from ainv.features.history import History
from ainv.models.registry import Ensemble
from ainv.pipeline.daily import SCORE_COLUMNS, ZONE, score_day


def run(start: date, end: date, out_name: str = "daily.csv") -> pd.DataFrame:
    ddir = data_dir()
    now = pd.Timestamp.now(tz="UTC")
    full = History.load(ddir, ZONE, now, end, allow_historical=True)
    prices = read_asof(ddir, "price", ZONE, now, allow_historical=True).set_index("ts_utc")
    params = BatteryParams.from_config("primary")
    ens = Ensemble()
    rows = []
    t0 = time.time()
    day = start
    while day <= end:
        s, e = delivery_bounds(day)
        act = prices.loc[(prices.index >= s) & (prices.index < e), "value"]
        if len(act) == n_quarter_hours(day):
            slots = ens.forecast(full.until(day - timedelta(days=1)), day)
            if slots:
                fc = pd.DataFrame({k: slots_to_day(v, day) for k, v in slots.items()})
                for r in score_day(fc, act.to_numpy(float), day, params):
                    r.update(phase="retrospective", on_time=True)
                    rows.append(r)
        day += timedelta(days=1)
    df = pd.DataFrame(rows, columns=SCORE_COLUMNS)
    out = REPO_ROOT / "scores" / "retrospective" / out_name
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False, lineterminator="\n", float_format="%.4f")
    print(f"[backtest] {df['delivery_day'].nunique()} days scored in {time.time() - t0:.0f}s; "
          f"model errors: {len(ens.errors)} -> {out}")
    return df


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ainv.pipeline.backtest")
    p.add_argument("--start", type=date.fromisoformat, required=True)
    p.add_argument("--end", type=date.fromisoformat, required=True)
    args = p.parse_args(argv)
    run(args.start, args.end)
    return 0


if __name__ == "__main__":
    sys.exit(main())
