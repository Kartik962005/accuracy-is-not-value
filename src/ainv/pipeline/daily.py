"""Daily jobs: seal tomorrow's forecasts before the gate, and score sealed days once prices exist.

``python -m ainv.pipeline.daily forecast [--force]``
    Runs only between 10:00 and 10:55 Brussels time (unless --force, used for dry runs into a
    temporary folder). Loads every input as of now (before the 11:00 cutoff), runs all models
    for delivery day D+1, solves the battery for each forecast, and writes
    ``forecasts/YYYY/MM/DD.csv`` + ``.json`` + ``.sha256`` and ``schedules/YYYY/MM/DD.csv``.
    An existing sealed file is never overwritten.

``python -m ainv.pipeline.daily score``
    For every sealed day not yet scored whose actual prices are complete, computes accuracy,
    shape and value per model and appends daily aggregates to ``scores/daily.csv``. Only
    aggregates are written: never actual prices, per-quarter-hour errors or revenue.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import date, timedelta
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd

from ainv.battery.lp import BatteryParams, optimise
from ainv.battery.simulate import value_of_forecast
from ainv.config import REPO_ROOT, data_dir, load_config
from ainv.data.asof import read_asof
from ainv.data.calendar import (
    BERLIN,
    BRUSSELS,
    cutoff_utc,
    delivery_bounds,
    n_quarter_hours,
    quarter_hours,
    slots_to_day,
)
from ainv.eval.metrics import day_metrics
from ainv.features.history import FUNDAMENTALS, History
from ainv.models.registry import Ensemble

ZONE = "DE_LU"
SCORE_COLUMNS = ["delivery_day", "model", "phase", "on_time", "mae", "rmse", "rmae", "spearman",
                 "pearson", "cheap_hit", "dear_hit", "spread_err", "realised_eur", "oracle_eur",
                 "regret_eur", "used_milp"]


def day_path(root: Path, folder: str, day: date, suffix: str) -> Path:
    return root / folder / f"{day:%Y}" / f"{day:%m}" / f"{day:%d}{suffix}"


def live_from() -> date:
    return min(date.fromisoformat(m["live_from"]) for m in load_config("models")["models"].values())


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def make_forecast(hist: History, target: date) -> tuple[dict[str, np.ndarray], dict[str, str]]:
    """Return {model: values on the target day's real quarter-hours} and model errors."""
    ens = Ensemble()
    slots = ens.forecast(hist, target)
    return {k: np.round(slots_to_day(v, target), 2) for k, v in slots.items()}, ens.errors


def seal(root: Path, target: date, forecasts: dict[str, np.ndarray], meta: dict) -> list[Path]:
    """Write the sealed forecast, its metadata, its hash file and the battery schedules."""
    csv_path = day_path(root, "forecasts", target, ".csv")
    if csv_path.exists():
        raise FileExistsError(f"{csv_path} is already sealed; sealed files are never edited")
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    qh = quarter_hours(target)
    table = pd.DataFrame({"ts_utc": qh.strftime("%Y-%m-%dT%H:%M:%SZ"),
                          "local_time": qh.tz_convert(BERLIN).strftime("%H:%M%z")})
    for name, vals in forecasts.items():
        table[name] = vals
    table.to_csv(csv_path, index=False, lineterminator="\n", float_format="%.2f")
    json_path = csv_path.with_suffix(".json")
    json_path.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                         newline="\n")
    sha_path = csv_path.with_suffix(".sha256")
    sha_path.write_text(f"{_sha(csv_path)}  {csv_path.name}\n{_sha(json_path)}  {json_path.name}\n",
                        encoding="utf-8", newline="\n")

    params = BatteryParams.from_config("primary")
    rows = []
    for name, vals in forecasts.items():
        s = optimise(vals, params)
        rows.append(pd.DataFrame({"ts_utc": table["ts_utc"], "model": name,
                                  "charge_mw": np.round(s.charge, 4),
                                  "discharge_mw": np.round(s.discharge, 4),
                                  "soc_mwh": np.round(s.soc, 4)}))
    sched_path = day_path(root, "schedules", target, ".csv")
    sched_path.parent.mkdir(parents=True, exist_ok=True)
    pd.concat(rows).to_csv(sched_path, index=False, lineterminator="\n")
    return [csv_path, json_path, sha_path, sched_path]


def forecast_job(root: Path, ddir: Path, force: bool = False,
                 now: pd.Timestamp | None = None) -> list[Path]:
    """Seal the forecast for tomorrow if inside the pre-gate window."""
    now = now or pd.Timestamp.now(tz="UTC")
    local = now.tz_convert(BRUSSELS)
    issue = local.date()
    target = issue + timedelta(days=1)
    in_window = 10 <= local.hour < 11 and local.minute < 55
    if not in_window and not force:
        print(f"[forecast] outside the 10:00-10:55 Brussels window ({local:%H:%M}); nothing to do")
        return []
    if day_path(root, "forecasts", target, ".csv").exists():
        print(f"[forecast] {target} already sealed")
        return []
    cut = min(now, cutoff_utc(issue))
    hist = History.load(ddir, ZONE, cut, issue)
    forecasts, errors = make_forecast(hist, target)
    if not forecasts:
        raise RuntimeError(f"no model could forecast {target}: {errors}")
    latest = {s: (str(hist.price.index.max()) if s == "price" else
                  str(hist.fund[s].index.max()) if len(hist.fund[s]) else None)
              for s in ("price", *FUNDAMENTALS)}
    meta = {
        "delivery_day": target.isoformat(), "issue_day": issue.isoformat(),
        "issued_at_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "cutoff_utc": cut.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "phase": "live" if target >= live_from() else "pilot",
        "zone": ZONE, "models": list(forecasts), "model_errors": errors,
        "latest_input_day": latest, "code_commit": _git_commit(),
        "packages": {p: version(p) for p in ("numpy", "pandas", "scikit-learn", "scipy")},
    }
    paths = seal(root, target, forecasts, meta)
    print(f"[forecast] sealed {target} with {len(forecasts)} models; errors: {list(errors)}")
    return paths


def _sealed_at(path: Path) -> pd.Timestamp | None:
    """Time of the commit that first added a sealed file (None if not committed)."""
    try:
        out = subprocess.run(["git", "log", "--diff-filter=A", "--format=%cI", "--",
                              str(path.relative_to(REPO_ROOT))], cwd=REPO_ROOT,
                             capture_output=True, text=True, check=True).stdout.split()
        return pd.Timestamp(out[-1]).tz_convert("UTC") if out else None
    except Exception:  # noqa: BLE001
        return None


def score_day(forecasts: pd.DataFrame, actual: np.ndarray, target: date,
              params: BatteryParams) -> list[dict]:
    """Score every model column of one sealed day against the actual prices (aggregates only)."""
    models = [c for c in forecasts.columns if c not in ("ts_utc", "local_time")]
    oracle = optimise(actual, params)
    rows = []
    for m in models:
        f = forecasts[m].to_numpy(float)
        _, val = value_of_forecast(f, actual, params, oracle=oracle)
        rows.append({"delivery_day": target.isoformat(), "model": m, **day_metrics(f, actual),
                     "realised_eur": val.realised, "oracle_eur": val.oracle,
                     "regret_eur": val.regret, "used_milp": val.used_milp})
    naive = next((r["mae"] for r in rows if r["model"] == "naive_week"), np.nan)
    for r in rows:
        r["rmae"] = r["mae"] / naive if naive and np.isfinite(naive) else np.nan
    return rows


def score_job(root: Path, ddir: Path, now: pd.Timestamp | None = None) -> int:
    """Score all sealed, unscored days whose actual prices are complete. Returns #days scored."""
    now = now or pd.Timestamp.now(tz="UTC")
    out_path = root / "scores" / "daily.csv"
    done = set()
    if out_path.exists():
        done = set(pd.read_csv(out_path, usecols=["delivery_day"])["delivery_day"])
    params = BatteryParams.from_config("primary")
    new_rows = []
    for csv_path in sorted((root / "forecasts").glob("*/*/*.csv")):
        target = date(int(csv_path.parts[-3]), int(csv_path.parts[-2]), int(csv_path.stem))
        if target.isoformat() in done:
            continue
        s, e = delivery_bounds(target)
        act = read_asof(ddir, "price", ZONE, now, s, e, allow_historical=True)
        if len(act) != n_quarter_hours(target):
            print(f"[score] {target}: actual prices not complete yet")
            continue
        meta = json.loads(csv_path.with_suffix(".json").read_text(encoding="utf-8"))
        sealed = _sealed_at(csv_path)
        gate = cutoff_utc(target - timedelta(days=1), "12:00")
        on_time = bool(sealed is not None and sealed <= gate)
        rows = score_day(pd.read_csv(csv_path), act["value"].to_numpy(float), target, params)
        for r in rows:
            r.update(phase=meta.get("phase", "pilot"), on_time=on_time)
        new_rows.extend(rows)
        print(f"[score] {target}: scored {len(rows)} models (on_time={on_time})")
    if new_rows:
        df = pd.DataFrame(new_rows)[SCORE_COLUMNS]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out_path, mode="a", header=not out_path.exists(), index=False,
                  lineterminator="\n", float_format="%.4f")
    return len({r["delivery_day"] for r in new_rows})


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ainv.pipeline.daily")
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("forecast")
    f.add_argument("--force", action="store_true", help="ignore the time window (dry runs)")
    f.add_argument("--out", type=Path, default=REPO_ROOT, help="root folder to write into")
    sub.add_parser("score")
    args = p.parse_args(argv)
    if args.cmd == "forecast":
        forecast_job(args.out, data_dir(), force=args.force)
    else:
        score_job(REPO_ROOT, data_dir())
    return 0


if __name__ == "__main__":
    sys.exit(main())
