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
import time as _time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

from ainv.config import data_dir
from ainv.data.calendar import BERLIN, QUARTER_HOUR_START, delivery_bounds
from ainv.data.checks import check_day, log_issues
from ainv.data.entsoe_client import GROUPS, EntsoeError, fetch_group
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
    total, failed = 0, []
    for group in GROUPS:
        fetched_at = _now()
        try:
            df = fetch_group(group, zone, start, end)
        except (EntsoeError, requests.RequestException) as exc:
            failed.append(group)
            print(f"[live] {group}: FAILED ({exc}); other series continue")
            continue
        written = write_snapshots(df, ddir, fetched_at, vintage="live")
        total += _record(written, ddir, fetched_at)
        print(f"[live] {group}: {len(df)} rows fetched, {len(written)} new snapshot file(s)")
    if failed:
        raise EntsoeError(f"live collection failed for {failed} (saved the rest)")
    return total


def _month_chunks(start: date, end: date):
    cur = start
    while cur <= end:
        nxt = (pd.Timestamp(cur) + pd.offsets.MonthBegin(1)).date()
        last = min(nxt - timedelta(days=1), end)
        yield cur, last
        cur = last + timedelta(days=1)


PROGRESS_FILE = "logs/backfill_progress.json"
CHUNK_DAYS = {"price": 31, "load_fc": 31, "wind_solar_fc": 7}


def fetch_split(group: str, zone: str, a: date, b: date) -> pd.DataFrame:
    """Fetch delivery days [a, b]; if ENTSO-E fails (e.g. server timeout on a large request),
    split the range in half and fetch each half, down to single days."""
    s, _ = delivery_bounds(a)
    _, e = delivery_bounds(b)
    try:
        return fetch_group(group, zone, s, e)
    except (EntsoeError, requests.RequestException):
        if a >= b:
            raise
        mid = a + (b - a) // 2
        print(f"[backfill] {group} {a}..{b} failed; splitting at {mid}")
        return pd.concat([fetch_split(group, zone, a, mid),
                          fetch_split(group, zone, mid + timedelta(days=1), b)],
                         ignore_index=True)


def _sub_chunks(a: date, b: date, days: int):
    cur = a
    while cur <= b:
        last = min(cur + timedelta(days=days - 1), b)
        yield cur, last
        cur = last + timedelta(days=1)


def backfill(ddir: Path, start: date, end: date, zone: str = ZONE,
             budget_s: float | None = None) -> tuple[int, bool]:
    """Download [start, end] delivery days in monthly chunks as ``historical_latest``.

    Finished chunks are recorded in ``logs/backfill_progress.json`` and skipped next time, so a
    slow API can be worked through over several runs. With ``budget_s`` no new chunk is started
    once that many seconds have passed. Returns (files written, all chunks finished).
    """
    progress_path = ddir / PROGRESS_FILE
    progress_path.parent.mkdir(parents=True, exist_ok=True)
    done = set(json.loads(progress_path.read_text())) if progress_path.exists() else set()
    t0 = _time.monotonic()
    total = 0
    for a, b in _month_chunks(start, end):
        key = f"{a}..{b}"
        if key in done:
            continue
        if budget_s is not None and _time.monotonic() - t0 > budget_s:
            print(f"[backfill] time budget used; resuming from {a} next run")
            return total, False
        for group in GROUPS:
            for ca, cb in _sub_chunks(a, b, CHUNK_DAYS.get(group, 31)):
                fetched_at = _now()
                df = fetch_split(group, zone, ca, cb)
                written = write_snapshots(df, ddir, fetched_at, vintage="historical_latest")
                total += _record(written, ddir, fetched_at)
                print(f"[backfill] {ca}..{cb} {group}: {len(df)} rows, {len(written)} file(s)")
        done.add(key)
        progress_path.write_text(json.dumps(sorted(done), indent=2), newline="\n")
    return total, True


def ensure_backfill(ddir: Path, zone: str = ZONE, budget_s: float | None = None) -> bool:
    """Run (or continue) the history backfill until it has completed once; True if it ran."""
    marker = ddir / BACKFILL_MARKER
    if marker.exists():
        print("[backfill] already done")
        return False
    end = _now().tz_convert(BERLIN).date()
    n, finished = backfill(ddir, QUARTER_HOUR_START, end, zone, budget_s)
    if finished:
        marker.write_text(json.dumps({"start": QUARTER_HOUR_START.isoformat(),
                                      "end": end.isoformat(), "files_last_run": n,
                                      "completed_at_utc": _now().isoformat()}, indent=2),
                          newline="\n")
    return True


def heartbeat(repo_root: Path) -> None:
    """Write ``status/heartbeat.json`` in the public repo with today's date only.

    It changes once a day, so the daily commit keeps GitHub from disabling scheduled workflows
    (they stop after 60 days without repository activity). It contains no data.
    """
    path = repo_root / "status" / "heartbeat.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    today = _now().tz_convert(BERLIN).date().isoformat()
    path.write_text(json.dumps({"collector_ran_on": today}, indent=2) + "\n",
                    encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ainv.pipeline.collect")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("live")
    sub.add_parser("heartbeat")
    b = sub.add_parser("backfill")
    b.add_argument("--start", type=date.fromisoformat, required=True)
    b.add_argument("--end", type=date.fromisoformat, default=None)
    eb = sub.add_parser("ensure-backfill")
    eb.add_argument("--budget-minutes", type=float, default=None,
                    help="stop starting new months after this many minutes (resume next run)")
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
        backfill(ddir, args.start, args.end or _now().tz_convert(BERLIN).date())[0]
    else:
        budget = args.budget_minutes * 60 if args.budget_minutes else None
        ensure_backfill(ddir, budget_s=budget)
    return 0


if __name__ == "__main__":
    sys.exit(main())
