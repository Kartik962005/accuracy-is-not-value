"""Quality checks for one delivery day of one series.

A 200 OK answer does not mean the day is complete, so every day is checked for the expected
number of quarter-hours (92/96/100), duplicates, gaps, PT15M resolution, and (for prices) the
SDAC price limits. Issues are returned as short strings that never contain data values, so
they can be logged publicly.
"""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import pandas as pd

from ainv.config import price_limits
from ainv.data.calendar import QUARTER_HOUR_START, n_quarter_hours, quarter_hours


def check_day(df: pd.DataFrame, day: date, series: str) -> list[str]:
    """Return a list of issue codes for one delivery day (empty list = clean).

    ``df`` has columns ``ts_utc, value`` and optionally ``resolution``.
    """
    issues = []
    expected = n_quarter_hours(day)
    ts = pd.DatetimeIndex(pd.to_datetime(df["ts_utc"], utc=True))
    if ts.duplicated().any():
        issues.append("duplicate_timestamps")
    if len(df) != expected:
        issues.append(f"points_{len(df)}_expected_{expected}")
    missing = quarter_hours(day).difference(ts)
    if len(missing):
        issues.append(f"gaps_{len(missing)}")
    if "resolution" in df and day >= QUARTER_HOUR_START:
        res = set(df["resolution"].dropna())
        if res and res != {"PT15M"}:
            issues.append("resolution_not_PT15M")
    if df["value"].isna().any():
        issues.append("missing_values")
    if series == "price" and len(df):
        floor, cap = price_limits(day)
        if ((df["value"] < floor) | (df["value"] > cap)).any():
            issues.append("outside_price_limits")
    return issues


def log_issues(path: Path, day: date, series: str, zone: str, issues: list[str],
               checked_at: pd.Timestamp) -> None:
    """Append issues to a CSV log (``checked_at_utc, delivery_day, zone, series, issue``)."""
    if not issues:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        if new:
            w.writerow(["checked_at_utc", "delivery_day", "zone", "series", "issue"])
        for issue in issues:
            w.writerow([checked_at.strftime("%Y-%m-%dT%H:%M:%SZ"), day.isoformat(), zone,
                        series, issue])
