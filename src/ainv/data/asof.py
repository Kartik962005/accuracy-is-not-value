"""As-of reads: for each timestamp, the newest value fetched before a cutoff.

This is the point-in-time rule that keeps hindsight out of every forecast. It runs one DuckDB
query over the Parquet snapshots:

    SELECT ts_utc, value FROM read_parquet(...)
    WHERE fetched_at_utc < $cutoff
    QUALIFY row_number() OVER (PARTITION BY ts_utc ORDER BY fetched_at_utc DESC) = 1

For development on past days, ``allow_historical=True`` also admits the one-off backfill
(vintage ``historical_latest``), whose fetch time is after those days' cutoffs. Live forecasts
never set it.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd


def read_asof(data_dir: Path, series: str, zone: str, cutoff_utc: pd.Timestamp,
              start_utc: pd.Timestamp | None = None, end_utc: pd.Timestamp | None = None,
              allow_historical: bool = False) -> pd.DataFrame:
    """Return ``ts_utc, value`` known before ``cutoff_utc`` for ts in [start_utc, end_utc).

    Rows are sorted by ``ts_utc``; an empty frame is returned if no snapshot exists.
    """
    root = Path(data_dir) / "raw" / series / zone
    if not root.exists() or not any(root.rglob("*.parquet")):
        return pd.DataFrame({"ts_utc": pd.Series(dtype="datetime64[ns, UTC]"),
                             "value": pd.Series(dtype=float)})
    pattern = (root / "**" / "*.parquet").as_posix()
    where = ["(fetched_at_utc < $cutoff" + (" OR vintage = 'historical_latest')" if
                                            allow_historical else ")")]
    params = {"cutoff": pd.Timestamp(cutoff_utc).tz_convert("UTC").to_pydatetime()}
    if start_utc is not None:
        where.append("ts_utc >= $start")
        params["start"] = pd.Timestamp(start_utc).tz_convert("UTC").to_pydatetime()
    if end_utc is not None:
        where.append("ts_utc < $end")
        params["end"] = pd.Timestamp(end_utc).tz_convert("UTC").to_pydatetime()
    sql = f"""
        SELECT ts_utc, value
        FROM read_parquet('{pattern}', hive_partitioning = true, union_by_name = true)
        WHERE {' AND '.join(where)}
        QUALIFY row_number() OVER (PARTITION BY ts_utc ORDER BY fetched_at_utc DESC) = 1
        ORDER BY ts_utc
    """
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        df = con.execute(sql, params).df()
    df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    return df.reset_index(drop=True)
