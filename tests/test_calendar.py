"""Delivery-day boundaries, clock changes, cutoff and the 96-slot representation."""

from datetime import date

import numpy as np
import pandas as pd

from ainv.data.calendar import (
    cutoff_utc,
    day_to_slots,
    delivery_bounds,
    n_quarter_hours,
    quarter_hours,
    series_to_slot_matrix,
    slots_to_day,
)

SPRING = date(2026, 3, 29)
AUTUMN = date(2026, 10, 25)
WINTER = date(2026, 12, 9)
SUMMER = date(2026, 7, 1)


def test_points_per_day():
    assert n_quarter_hours(WINTER) == 96
    assert n_quarter_hours(SUMMER) == 96
    assert n_quarter_hours(SPRING) == 92
    assert n_quarter_hours(AUTUMN) == 100
    assert n_quarter_hours(date(2027, 3, 28)) == 92
    assert n_quarter_hours(date(2025, 10, 26)) == 100


def test_delivery_bounds_winter_and_summer():
    s, e = delivery_bounds(WINTER)
    assert s == pd.Timestamp("2026-12-08 23:00", tz="UTC")
    assert e == pd.Timestamp("2026-12-09 23:00", tz="UTC")
    s, _ = delivery_bounds(SUMMER)
    assert s == pd.Timestamp("2026-06-30 22:00", tz="UTC")


def test_cutoff_is_11_brussels():
    assert cutoff_utc(WINTER) == pd.Timestamp("2026-12-09 10:00", tz="UTC")
    assert cutoff_utc(SUMMER) == pd.Timestamp("2026-07-01 09:00", tz="UTC")


def test_clock_change_slots_roundtrip():
    for day in (SPRING, AUTUMN, WINTER):
        vals = np.arange(n_quarter_hours(day), dtype=float)
        slots = day_to_slots(vals, day)
        assert slots.shape == (96,)
        back = slots_to_day(slots, day)
        assert back.shape == (n_quarter_hours(day),)
    spring = day_to_slots(np.arange(92.0), SPRING)
    assert np.isnan(spring[8:12]).all() and not np.isnan(spring[:8]).any()
    autumn = day_to_slots(np.arange(100.0), AUTUMN)
    assert not np.isnan(autumn).any()
    assert autumn[8] == (8 + 12) / 2


def test_series_to_slot_matrix_drops_incomplete_days():
    qh = quarter_hours(WINTER).append(quarter_hours(date(2026, 12, 10))[:50])
    m = series_to_slot_matrix(qh, np.ones(len(qh)))
    assert list(m.index) == [WINTER]
    assert m.shape == (1, 96)
