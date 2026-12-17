"""Data collector: snapshot ENTSO-E inputs into the private data repo.

Commands (``python -m ainv.pipeline.collect <command>``):

``live``
    Fetch prices, load forecast and wind/solar forecasts for delivery days yesterday..tomorrow
    (Berlin) and save any new or changed snapshot with vintage ``live``. Run on a schedule by
    ``.github/workflows/collect.yml``; the first snapshot of a day records when it arrived.
``backfill --start YYYY-MM-DD [--end YYYY-MM-DD]``
    One-off download of history in monthly chunks, saved with vintage ``historical_latest``.
``ensure-backfill``
    Run the backfill from 1 Oct 2025 to today if it has never completed (marker file).

Nothing here prints data values: logs show only counts, days and issue codes.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from ainv.config import data_dir
from ainv.data.calendar import BERLIN, QUARTER_HOUR_START, delivery_bounds
from ainv.data.checks import check_day, log_issues
from ainv.data.entsoe_client import GROUPS, fetch_group
from ainv.data.snapshot import write_snapshots

ZONE = "DE_LU"
BACKFILL_MARKER = "backfill_done.json"


def _now() -> pd.Timestamp:
    return pd.Timestamp.now(tz="UTC")


def _record(written: list[Path], ddir: Path, fetched_at: pd.Timestamp) -> int:
    """Check each newly written snapshot and log arrivals and issues in the data repo."""
    arrivals = ddir / "logs" / "arrivals.csv"
    arrivals.parent.mkdir(parents=True, exist_ok=True)
    new = not arrivals.exists()
    with open(arrivals, "a", encoding="utf-8", newline="") as f:
        if new:
            f.write("fetched_at_utc,series,zone,delivery_day,n_points,issues\n")
        for path in written:
            snap = pd.read_parquet(path)
            series, zone = snap["series"].iloc[0], snap["zone"].iloc[0]
            day = date.fromisoformat(path.parent.name.split("=", 1)[1])
            issues = check_day(snap, day, series)
            log_issues(ddir / "logs" / "data_issues.csv", day, series, zone, issues, fetched_at)
            f.write(f"{fetched_at:%Y-%m-%dT%H:%M:%SZ},{series},{zone},{day},{len(snap)},"
                    f"{'|'.join(issues)}\n")
    return len(written)


def collect_live(ddir: Path, zone: str = ZONE) -> int:
    """Fetch yesterday..tomorrow for every group and save changed snapshots. Returns #files."""
    today = _now().tz_convert(BERLIN).date()
    start, _ = delivery_bounds(today - timedelta(days=1))
    _, end = delivery_bounds(today + timedelta(days=1))
    total = 0
    for group in GROUPS:
        fetched_at = _now()
        df = fetch_group(group, zone, start, end)
        written = write_snapshots(df, ddir, fetched_at, vintage="live")
        total += _record(written, ddir, fetched_at)
        print(f"[live] {group}: {len(df)} rows fetched, {len(written)} new snapshot file(s)")
    return total


def _month_chunks(start: date, end: date):
    cur = start
    while cur <= end:
        nxt = (pd.Timestamp(cur) + pd.offsets.MonthBegin(1)).date()
        last = min(nxt - timedelta(days=1), end)
        yield cur, last
        cur = last + timedelta(days=1)


def backfill(ddir: Path, start: date, end: date, zone: str = ZONE) -> int:
    """Download [start, end] delivery days in monthly chunks as ``historical_latest``."""
    total = 0
    for a, b in _month_chunks(start, end):
        s, _ = delivery_bounds(a)
        _, e = delivery_bounds(b)
        for group in GROUPS:
            fetched_at = _now()
            df = fetch_group(group, zone, s, e)
            written = write_snapshots(df, ddir, fetched_at, vintage="historical_latest")
            total += _record(written, ddir, fetched_at)
            print(f"[backfill] {a}..{b} {group}: {len(df)} rows, {len(written)} file(s)")
    return total


def ensure_backfill(ddir: Path, zone: str = ZONE) -> bool:
    """Run the full backfill once; returns True if it ran."""
    marker = ddir / BACKFILL_MARKER
    if marker.exists():
        print("[backfill] already done")
        return False
    end = _now().tz_convert(BERLIN).date()
    n = backfill(ddir, QUARTER_HOUR_START, end, zone)
    marker.write_text(json.dumps({"start": QUARTER_HOUR_START.isoformat(), "end": end.isoformat(),
                                  "files": n, "completed_at_utc": _now().isoformat()}, indent=2))
    return True


def heartbeat(repo_root: Path) -> None:
    """Write ``status/heartbeat.json`` in the public repo with today's date only.

    It changes once a day, so the daily commit keeps GitHub from disabling scheduled workflows
    (they stop after 60 days without repository activity). It contains no data.
    """
    path = repo_root / "status" / "heartbeat.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    today = _now().tz_convert(BERLIN).date().isoformat()
    path.write_text(json.dumps({"collector_ran_on": today}, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ainv.pipeline.collect")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("live")
    sub.add_parser("heartbeat")
    b = sub.add_parser("backfill")
    b.add_argument("--start", type=date.fromisoformat, required=True)
    b.add_argument("--end", type=date.fromisoformat, default=None)
    sub.add_parser("ensure-backfill")
    args = p.parse_args(argv)
    if args.cmd == "heartbeat":
        from ainv.config import REPO_ROOT

        heartbeat(REPO_ROOT)
        return 0
    ddir = data_dir()
    ddir.mkdir(parents=True, exist_ok=True)
    if args.cmd == "live":
        collect_live(ddir)
    elif args.cmd == "backfill":
        backfill(ddir, args.start, args.end or _now().tz_convert(BERLIN).date())
    else:
        ensure_backfill(ddir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
