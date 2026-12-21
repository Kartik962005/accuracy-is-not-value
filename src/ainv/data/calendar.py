"""Delivery days, quarter-hours, the data cutoff, and the 96-slot day representation.

All timestamps are UTC internally. Europe/Berlin is used only to decide which delivery day a
quarter-hour belongs to. A normal day has 96 quarter-hours; the spring clock change has 92 and
the autumn clock change 100.

Models work on a fixed 96-slot vector per day, one slot per local minute-of-day
(00:00, 00:15, ..., 23:45). ``day_to_slots`` collapses a real day onto the slots (the repeated
autumn hour is averaged; the missing spring hour becomes NaN) and ``slots_to_day`` expands slot
values back onto the real quarter-hours of a day.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

UTC = ZoneInfo("UTC")
BERLIN = ZoneInfo("Europe/Berlin")
BRUSSELS = ZoneInfo("Europe/Brussels")
QH = pd.Timedelta(minutes=15)
N_SLOTS = 96
QUARTER_HOUR_START = date(2025, 10, 1)


def delivery_bounds(day: date) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Return the [start, end) of delivery day ``day`` as UTC timestamps."""
    start = datetime.combine(day, time(0), tzinfo=BERLIN)
    end = datetime.combine(day + timedelta(days=1), time(0), tzinfo=BERLIN)
    return pd.Timestamp(start).tz_convert(UTC), pd.Timestamp(end).tz_convert(UTC)


def quarter_hours(day: date) -> pd.DatetimeIndex:
    """Return the UTC start times of every quarter-hour of delivery day ``day``."""
    start, end = delivery_bounds(day)
    return pd.date_range(start, end, freq=QH, inclusive="left")


def n_quarter_hours(day: date) -> int:
    """Return 92, 96 or 100: the number of quarter-hours in delivery day ``day``."""
    start, end = delivery_bounds(day)
    return int((end - start) / QH)


def delivery_day_of(ts: pd.Timestamp | pd.DatetimeIndex):
    """Return the delivery day(s) that UTC timestamp(s) belong to."""
    local = ts.tz_convert(BERLIN)
    if isinstance(local, pd.DatetimeIndex):
        return np.array([d.date() for d in local])
    return local.date()


def cutoff_utc(issue_day: date, cutoff: str = "11:00") -> pd.Timestamp:
    """Return the data cutoff for a forecast issued on ``issue_day`` (for delivery day + 1).

    The cutoff is a Brussels wall-clock time on the issue day, returned in UTC.
    """
    hh, mm = (int(x) for x in cutoff.split(":"))
    return pd.Timestamp(datetime.combine(issue_day, time(hh, mm), tzinfo=BRUSSELS)).tz_convert(UTC)


def slot_of(ts_utc: pd.DatetimeIndex) -> np.ndarray:
    """Return the 0..95 slot (local minute-of-day // 15) of each UTC timestamp."""
    local = ts_utc.tz_convert(BERLIN)
    return (local.hour * 4 + local.minute // 15).to_numpy()


def day_to_slots(values: np.ndarray | pd.Series, day: date) -> np.ndarray:
    """Collapse one delivery day's quarter-hour values onto 96 local slots.

    ``values`` must have exactly ``n_quarter_hours(day)`` entries in time order. On the autumn
    day the two values of each repeated slot are averaged; on the spring day the four missing
    slots are NaN.
    """
    vals = np.asarray(values, dtype=float)
    qhs = quarter_hours(day)
    if len(vals) != len(qhs):
        raise ValueError(f"{day}: expected {len(qhs)} values, got {len(vals)}")
    slots = slot_of(qhs)
    total = np.bincount(slots, weights=vals, minlength=N_SLOTS)
    count = np.bincount(slots, minlength=N_SLOTS)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = total / count
    out[count == 0] = np.nan
    return out


def slots_to_day(slot_values: np.ndarray, day: date) -> np.ndarray:
    """Expand 96 slot values onto the real quarter-hours of ``day`` (92, 96 or 100 values)."""
    sv = np.asarray(slot_values, dtype=float)
    if sv.shape != (N_SLOTS,):
        raise ValueError(f"expected {N_SLOTS} slot values, got shape {sv.shape}")
    return sv[slot_of(quarter_hours(day))]


def fill_slot_gaps(slot_values: np.ndarray) -> np.ndarray:
    """Fill NaN slots (the spring gap) by linear interpolation between neighbouring slots."""
    sv = np.asarray(slot_values, dtype=float).copy()
    bad = np.isnan(sv)
    if bad.all():
        return sv
    if bad.any():
        idx = np.arange(N_SLOTS)
        sv[bad] = np.interp(idx[bad], idx[~bad], sv[~bad])
    return sv


def series_to_slot_matrix(ts_utc: pd.Series | pd.DatetimeIndex, values) -> pd.DataFrame:
    """Turn a long UTC series into a (delivery day x 96 slots) matrix.

    Days that do not have exactly the expected number of quarter-hours are dropped, so the matrix
    only contains complete days. Index: ``datetime.date``; columns: slots 0..95.
    """
    idx = pd.DatetimeIndex(ts_utc)
    s = pd.Series(np.asarray(values, dtype=float), index=idx).sort_index()
    s = s[~s.index.duplicated(keep="last")]
    days = delivery_day_of(s.index)
    rows = {}
    for day in sorted(set(days)):
        part = s[days == day]
        if len(part) != n_quarter_hours(day) or not part.index.equals(quarter_hours(day)):
            continue
        rows[day] = day_to_slots(part.to_numpy(), day)
    if not rows:
        return pd.DataFrame(columns=range(N_SLOTS), dtype=float)
    return pd.DataFrame.from_dict(rows, orient="index", columns=range(N_SLOTS)).sort_index()
