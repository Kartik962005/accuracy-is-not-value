"""End-to-end on synthetic data: collect-like snapshots -> forecast -> seal -> score -> site.

Also: sealed files are never overwritten, the site JSON carries no actual prices, and no sealed
forecast in git history was ever modified after it was first committed.
"""

import hashlib
import json
import subprocess
from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from ainv.config import REPO_ROOT
from ainv.data.calendar import quarter_hours
from ainv.data.snapshot import write_snapshots
from ainv.pipeline.daily import day_path, forecast_job, score_job
from ainv.site.build import FORBIDDEN_KEYS, build

SERIES = {"price": 80.0, "load_fc": 50000.0, "solar_fc": 8000.0, "wind_on_fc": 15000.0,
          "wind_off_fc": 3000.0}


def _make_data(ddir, first, last, fetched_at, seed=0):
    rng = np.random.default_rng(seed)
    frames = []
    day = first
    while day <= last:
        qh = quarter_hours(day)
        slot = np.arange(len(qh))
        for s, level in SERIES.items():
            if s == "price" and day == last:
                continue
            shape = np.sin(2 * np.pi * (slot - 30) / len(qh)) * (0.4 * level)
            frames.append(pd.DataFrame({"series": s, "zone": "DE_LU", "ts_utc": qh,
                                        "value": level + shape + rng.normal(0, 0.05 * level,
                                                                            len(qh)),
                                        "unit": "x", "resolution": "PT15M"}))
        day += timedelta(days=1)
    write_snapshots(pd.concat(frames), ddir, fetched_at)


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    ddir = tmp_path_factory.mktemp("data")
    root = tmp_path_factory.mktemp("root")
    issue = date(2026, 3, 27)
    now = pd.Timestamp("2026-03-27 09:30", tz="UTC")
    _make_data(ddir, date(2025, 12, 1), issue + timedelta(days=1), now - pd.Timedelta("1h"))
    paths = forecast_job(root, ddir, now=now)
    return ddir, root, issue + timedelta(days=1), paths


def test_seal_writes_files_with_matching_hash(run):
    _, root, target, paths = run
    assert len(paths) == 4
    csv = day_path(root, "forecasts", target, ".csv")
    fc = pd.read_csv(csv)
    assert len(fc) == 96 and {"naive_d1", "ew3", "lear", "histgb_fund"} <= set(fc.columns)
    sha_line = csv.with_suffix(".sha256").read_text().splitlines()[0]
    assert sha_line.split()[0] == hashlib.sha256(csv.read_bytes()).hexdigest()
    for p in paths:
        assert b"\r" not in p.read_bytes(), f"{p.name} has Windows line endings"
    meta = json.loads(csv.with_suffix(".json").read_text())
    assert meta["phase"] == "pilot" and meta["cutoff_utc"] <= "2026-03-27T10:00:00Z"


def test_sealed_file_is_never_overwritten(run):
    ddir, root, target, _ = run
    assert forecast_job(root, ddir, now=pd.Timestamp("2026-03-27 09:40", tz="UTC")) == []
    from ainv.pipeline.daily import seal
    with pytest.raises(FileExistsError):
        seal(root, target, {"x": np.zeros(96)}, {})


def test_outside_window_does_nothing(tmp_path):
    assert forecast_job(tmp_path, tmp_path, now=pd.Timestamp("2026-03-27 06:00", tz="UTC")) == []


def test_clock_change_day_flows_through(tmp_path):
    """Forecast for the 92-quarter-hour day 29 Mar 2026 (spring clock change)."""
    ddir, root = tmp_path / "d", tmp_path / "r"
    now = pd.Timestamp("2026-03-28 09:30", tz="UTC")
    _make_data(ddir, date(2025, 12, 1), date(2026, 3, 29), now - pd.Timedelta("1h"))
    forecast_job(root, ddir, now=now)
    fc = pd.read_csv(day_path(root, "forecasts", date(2026, 3, 29), ".csv"))
    assert len(fc) == 92


def test_score_and_site_have_no_prices(run, tmp_path):
    ddir, root, target, _ = run
    actual = pd.DataFrame({"series": "price", "zone": "DE_LU", "ts_utc": quarter_hours(target),
                           "value": np.linspace(10, 150, 96), "unit": "EUR/MWh",
                           "resolution": "PT15M"})
    write_snapshots(actual, ddir, pd.Timestamp("2026-03-27 12:00", tz="UTC"))
    assert score_job(root, ddir, now=pd.Timestamp("2026-03-27 13:00", tz="UTC")) == 1
    scores = pd.read_csv(root / "scores" / "daily.csv")
    assert (scores["oracle_eur"] >= scores["realised_eur"] - 1e-6).all()
    assert not any("actual" in c for c in scores.columns)
    out = build(root, tmp_path / "site")
    actual_vals = set(np.round(actual["value"], 2))
    for f in (out / "data").glob("*.json"):
        text = f.read_text()
        for key in FORBIDDEN_KEYS:
            assert f'"{key}"' not in text, f"{key} in {f.name}"
        obj = json.loads(text)
        _assert_no_price_curve(obj, actual_vals)
    assert (out / "index.html").exists() and (out / "leaderboard.html").exists()


def _assert_no_price_curve(obj, actual_vals):
    """No list of >= 92 numbers in the site JSON may equal the actual price curve."""
    if isinstance(obj, dict):
        for v in obj.values():
            _assert_no_price_curve(v, actual_vals)
    elif isinstance(obj, list):
        nums = [x for x in obj if isinstance(x, (int, float))]
        if len(nums) >= 92:
            assert set(np.round(nums, 2)) != actual_vals
        for v in obj:
            _assert_no_price_curve(v, actual_vals)


def test_sealed_unchanged():
    """No sealed forecast file changed after its first commit (hash check via git history)."""
    try:
        out = subprocess.run(["git", "log", "--format=", "--name-status", "--", "forecasts/"],
                             cwd=REPO_ROOT, capture_output=True, text=True, check=True).stdout
    except (FileNotFoundError, subprocess.CalledProcessError):
        pytest.skip("git history not available")
    modified = [ln for ln in out.splitlines() if ln and ln[0] in "MDR"
                and not ln.endswith(".gitkeep")]
    assert modified == [], f"sealed files were modified: {modified}"
