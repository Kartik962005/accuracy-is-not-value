"""Point-in-time snapshot store in the private data repo.

Every fetch is saved as one Parquet file per (series, zone, delivery day):

    raw/{series}/{zone}/delivery=YYYY-MM-DD/fetched=YYYYMMDDTHHMMSSZ.parquet

with columns ``series, zone, ts_utc, value, unit, resolution, fetched_at_utc, vintage``.
``vintage`` is ``live`` for snapshots taken by the scheduled collector (true pre-gate vintages)
and ``historical_latest`` for the one-off backfill (latest revision, possibly after the gate).

A new file is written only if the values differ from the newest existing snapshot of that
delivery day, so unchanged re-fetches cost nothing; the first file's timestamp records when the
data first arrived.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from ainv.data.calendar import delivery_day_of

COLUMNS = ["series", "zone", "ts_utc", "value", "unit", "resolution", "fetched_at_utc", "vintage"]


def day_dir(data_dir: Path, series: str, zone: str, day: date) -> Path:
    """Directory holding all snapshots of one series/zone/delivery day."""
    return Path(data_dir) / "raw" / series / zone / f"delivery={day.isoformat()}"


def latest_snapshot(data_dir: Path, series: str, zone: str, day: date) -> pd.DataFrame | None:
    """Return the newest snapshot for a delivery day, or None if there is none."""
    d = day_dir(data_dir, series, zone, day)
    files = sorted(d.glob("fetched=*.parquet")) if d.exists() else []
    return pd.read_parquet(files[-1]) if files else None


def _same(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    if len(a) != len(b):
        return False
    a = a.sort_values("ts_utc")
    b = b.sort_values("ts_utc")
    return bool(
        (a["ts_utc"].to_numpy() == b["ts_utc"].to_numpy()).all()
        and np.allclose(a["value"].to_numpy(float), b["value"].to_numpy(float), equal_nan=True)
    )


def write_snapshots(df: pd.DataFrame, data_dir: Path, fetched_at: pd.Timestamp,
                    vintage: str = "live") -> list[Path]:
    """Split a fetched long frame by series and delivery day and save new snapshots.

    Returns the paths written (unchanged days are skipped).
    """
    if df.empty:
        return []
    fetched_at = pd.Timestamp(fetched_at).tz_convert("UTC").floor("s")
    df = df.copy()
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    df["fetched_at_utc"] = fetched_at
    df["vintage"] = vintage
    df["_day"] = delivery_day_of(pd.DatetimeIndex(df["ts_utc"]))
    written = []
    for (series, zone, day), part in df.groupby(["series", "zone", "_day"], sort=True):
        part = part[COLUMNS].sort_values("ts_utc").reset_index(drop=True)
        prev = latest_snapshot(data_dir, series, zone, day)
        if prev is not None and _same(prev, part):
            continue
        out_dir = day_dir(data_dir, series, zone, day)
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"fetched={fetched_at.strftime('%Y%m%dT%H%M%SZ')}.parquet"
        part.to_parquet(path, index=False)
        written.append(path)
    return written
