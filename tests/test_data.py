"""ENTSO-E XML parsing, snapshots, the as-of cutoff and quality checks (synthetic data only)."""

from datetime import date

import numpy as np
import pandas as pd

from ainv.data.asof import read_asof
from ainv.data.calendar import cutoff_utc, delivery_bounds, quarter_hours
from ainv.data.checks import check_day
from ainv.data.entsoe_client import _select, parse_document
from ainv.data.snapshot import write_snapshots

NS = "urn:iec62325.351:tc57wg16:451-3:publicationdocument:7:3"


def _doc(points, curve="A03", start="2026-12-08T23:00Z", end="2026-12-09T23:00Z"):
    pts = "".join(f"<Point><position>{p}</position><price.amount>{v}</price.amount></Point>"
                  for p, v in points)
    return f"""<?xml version="1.0"?><Publication_MarketDocument xmlns="{NS}"><TimeSeries>
      <curveType>{curve}</curveType><Period><timeInterval><start>{start}</start><end>{end}</end>
      </timeInterval><resolution>PT15M</resolution>{pts}</Period></TimeSeries>
      </Publication_MarketDocument>""".encode()


def test_parse_a03_fills_forward():
    df = parse_document(_doc([(1, 10.0), (2, 20.0), (5, 7.0)]), "price.amount")
    assert len(df) == 96
    assert df["value"].iloc[:5].tolist() == [10.0, 20.0, 20.0, 20.0, 7.0]
    assert df["value"].iloc[-1] == 7.0
    assert df["ts_utc"].iloc[0] == pd.Timestamp("2026-12-08 23:00", tz="UTC")


def test_parse_a01_keeps_gaps():
    df = parse_document(_doc([(1, 1.0), (3, 3.0)], curve="A01"), "price.amount")
    assert len(df) == 2


def test_parse_no_data_ack():
    xml = b"""<Acknowledgement_MarketDocument xmlns="urn:x"><Reason><code>999</code>
      <text>No matching data found for Data item</text></Reason></Acknowledgement_MarketDocument>"""
    assert parse_document(xml, "quantity").empty


def test_select_prefers_15min():
    ts = pd.date_range("2026-12-08 23:00", periods=4, freq="15min", tz="UTC")
    raw = pd.DataFrame({"psr": None, "resolution": ["PT15M"] * 4 + ["PT60M"],
                        "ts_utc": list(ts) + [ts[0]], "value": [1, 2, 3, 4, 9.0],
                        "seq": 0, "series": "price"})
    out = _select(raw)
    assert out["resolution"].unique().tolist() == ["PT15M"] and len(out) == 4


def _frame(day, value, series="load_fc"):
    qh = quarter_hours(day)
    return pd.DataFrame({"series": series, "zone": "DE_LU", "ts_utc": qh,
                         "value": np.full(len(qh), value), "unit": "MW", "resolution": "PT15M"})


def test_snapshot_skips_unchanged(tmp_path):
    day = date(2026, 12, 10)
    t1 = pd.Timestamp("2026-12-09 08:00", tz="UTC")
    assert len(write_snapshots(_frame(day, 1.0), tmp_path, t1)) == 1
    assert write_snapshots(_frame(day, 1.0), tmp_path, t1 + pd.Timedelta("1h")) == []
    assert len(write_snapshots(_frame(day, 2.0), tmp_path, t1 + pd.Timedelta("2h"))) == 1


def test_cutoff(tmp_path):
    """Features for D+1 use only rows fetched before 11:00 Brussels on day D."""
    issue = date(2026, 12, 9)
    target = date(2026, 12, 10)
    cut = cutoff_utc(issue)
    write_snapshots(_frame(target, 1.0), tmp_path, cut - pd.Timedelta("2h"))
    write_snapshots(_frame(target, 2.0), tmp_path, cut - pd.Timedelta("1s"))
    write_snapshots(_frame(target, 99.0), tmp_path, cut + pd.Timedelta("1s"))
    s, e = delivery_bounds(target)
    got = read_asof(tmp_path, "load_fc", "DE_LU", cut, s, e)
    assert len(got) == 96 and (got["value"] == 2.0).all()
    later = read_asof(tmp_path, "load_fc", "DE_LU", cut + pd.Timedelta("1h"), s, e)
    assert (later["value"] == 99.0).all()


def test_historical_vintage_only_when_allowed(tmp_path):
    day = date(2026, 1, 15)
    write_snapshots(_frame(day, 5.0), tmp_path, pd.Timestamp("2026-12-17", tz="UTC"),
                    vintage="historical_latest")
    cut = cutoff_utc(date(2026, 1, 14))
    assert read_asof(tmp_path, "load_fc", "DE_LU", cut).empty
    assert len(read_asof(tmp_path, "load_fc", "DE_LU", cut, allow_historical=True)) == 96


def test_check_day():
    day = date(2026, 12, 10)
    assert check_day(_frame(day, 1.0), day, "load_fc") == []
    bad = _frame(day, 1.0).iloc[:90]
    issues = check_day(bad, day, "load_fc")
    assert "points_90_expected_96" in issues and "gaps_6" in issues
    assert "outside_price_limits" in check_day(_frame(day, 9000.0, "price"), day, "price")
