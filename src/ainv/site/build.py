"""Build the static website into ``_site/`` from our own outputs only.

Inputs: ``forecasts/`` (our sealed forecasts), ``schedules/`` (our battery decisions) and
``scores/`` (daily aggregates). Actual prices are never read here, so they cannot reach the site;
``test_site_no_prices`` scans the output JSON as a second line of defence.

    python -m ainv.site.build [--out _site]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import date
from pathlib import Path

import pandas as pd
from jinja2 import Environment, FileSystemLoader, select_autoescape

from ainv.config import REPO_ROOT, load_config
from ainv.eval.aggregate import as_records, leaderboard, tau, tau_over_time

HERE = Path(__file__).parent
PAGES = ["index.html", "leaderboard.html", "replay.html", "methods.html", "about.html"]
FORBIDDEN_KEYS = ("actual", "price_actual", "error_qh", "revenue_qh", "realised_qh")


def _latest_forecast(root: Path) -> dict | None:
    files = sorted((root / "forecasts").glob("*/*/*.csv"))
    if not files:
        return None
    csv = files[-1]
    fc = pd.read_csv(csv)
    meta = json.loads(csv.with_suffix(".json").read_text(encoding="utf-8"))
    sha = csv.with_suffix(".sha256").read_text(encoding="utf-8").split()[0]
    models = [c for c in fc.columns if c not in ("ts_utc", "local_time")]
    return {"delivery_day": meta["delivery_day"], "issued_at_utc": meta["issued_at_utc"],
            "phase": meta.get("phase"), "sha256": sha, "labels": fc["local_time"].str[:5].tolist(),
            "forecast": {m: fc[m].round(2).tolist() for m in models}}


def _schedules(root: Path, limit: int = 60) -> dict:
    out = {}
    for f in sorted((root / "schedules").glob("*/*/*.csv"))[-limit:]:
        day = f"{f.parts[-3]}-{f.parts[-2]}-{f.stem}"
        s = pd.read_csv(f)
        out[day] = {m: {"net_mw": (g["discharge_mw"] - g["charge_mw"]).round(3).tolist()}
                    for m, g in s.groupby("model", sort=False)}
    return out


def _scores(path: Path) -> pd.DataFrame:
    return pd.read_csv(path) if path.exists() else pd.DataFrame()


def _section(scores: pd.DataFrame) -> dict:
    if scores.empty:
        return {"days": 0, "board": [], "tau": None, "tau_series": [], "daily_capture": {}}
    board = leaderboard(scores)
    t = tau(board) if not board.empty else float("nan")
    ts = tau_over_time(scores)
    cap = (scores.assign(capture=scores["realised_eur"] / scores["oracle_eur"])
           .pivot_table(index="delivery_day", columns="model", values="capture"))
    return {
        "days": int(board["days"].max()) if not board.empty else 0,
        "board": as_records(board),
        "tau": None if pd.isna(t) else round(t, 3),
        "tau_series": [{"day": r.delivery_day, "tau": None if pd.isna(r.tau) else round(r.tau, 3)}
                       for r in ts.itertuples()],
        "daily_capture": {d: {m: (None if pd.isna(v) else round(float(v), 4))
                              for m, v in row.items()} for d, row in cap.iterrows()},
    }


def build(root: Path = REPO_ROOT, out: Path | None = None) -> Path:
    """Render all pages and JSON into ``out`` (default ``<root>/_site``)."""
    out = out or root / "_site"
    if out.exists():
        shutil.rmtree(out)
    (out / "data").mkdir(parents=True)
    scores = _scores(root / "scores" / "daily.csv")
    live = scores[scores["phase"] == "live"] if not scores.empty else scores
    pilot = scores[scores["phase"] == "pilot"] if not scores.empty else scores
    data = {
        "built_at_utc": pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M UTC"),
        "live_from": min(m["live_from"] for m in load_config("models")["models"].values()),
        "latest": _latest_forecast(root),
        "live": _section(live),
        "pilot": _section(pilot),
        "retrospective": _section(_scores(root / "scores" / "retrospective" / "daily.csv")),
        "schedules": _schedules(root),
    }
    for name, obj in data.items():
        (out / "data" / f"{name}.json").write_text(json.dumps(obj, default=str),
                                                   encoding="utf-8", newline="\n")
    env = Environment(loader=FileSystemLoader(HERE / "templates"),
                      autoescape=select_autoescape(["html"]))
    ctx = {k: v for k, v in data.items() if k != "schedules"}
    ctx["today"] = date.today().isoformat()
    for page in PAGES:
        html = env.get_template(page).render(**ctx)
        (out / page).write_text(html, encoding="utf-8", newline="\n")
    shutil.copytree(HERE / "static", out / "static", dirs_exist_ok=True)
    (out / ".nojekyll").write_text("", encoding="utf-8", newline="\n")
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="ainv.site.build")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args(argv)
    print(f"[site] built {build(out=args.out)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
