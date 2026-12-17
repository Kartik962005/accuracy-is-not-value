"""The history backfill resumes month by month and never refetches finished months."""

from datetime import date

import numpy as np
import pandas as pd

from ainv.data.calendar import delivery_day_of, quarter_hours
from ainv.pipeline import collect


def _fake_fetch(calls):
    def fetch(group, zone, start, end):
        calls.append((group, start))
        days = sorted(set(delivery_day_of(pd.date_range(start, end, freq="15min",
                                                        inclusive="left"))))
        qh = quarter_hours(days[0]).append([quarter_hours(d) for d in days[1:]])
        series = "price" if group == "price" else "load_fc"
        return pd.DataFrame({"series": series, "zone": zone, "ts_utc": qh,
                             "value": np.ones(len(qh)), "unit": "x", "resolution": "PT15M"})
    return fetch


def test_backfill_resumes(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(collect, "fetch_group", _fake_fetch(calls))
    n, finished = collect.backfill(tmp_path, date(2026, 1, 1), date(2026, 3, 31), budget_s=-1)
    assert not finished and n == 0 and calls == []
    n, finished = collect.backfill(tmp_path, date(2026, 1, 1), date(2026, 1, 31))
    assert finished and len(calls) == 1 + 1 + 5  # price, load monthly; wind/solar in 7-day pieces
    calls.clear()
    n, finished = collect.backfill(tmp_path, date(2026, 1, 1), date(2026, 2, 28))
    assert finished and len(calls) == 1 + 1 + 4
    assert min(c[1] for c in calls) == pd.Timestamp("2026-01-31 23:00", tz="UTC")


def test_fetch_split_halves_on_server_error(monkeypatch):
    calls = []
    ok = _fake_fetch(calls)

    def flaky(group, zone, start, end):
        if end - start > pd.Timedelta(days=2):
            raise collect.EntsoeError("HTTP 599")
        return ok(group, zone, start, end)

    monkeypatch.setattr(collect, "fetch_group", flaky)
    df = collect.fetch_split("price", "DE_LU", date(2026, 1, 1), date(2026, 1, 8))
    assert len(df) == 8 * 96 and df["ts_utc"].is_unique
