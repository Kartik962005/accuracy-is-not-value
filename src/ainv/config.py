"""Paths and configuration loading.

The public repo root is found from this file's location. The private data repo is found from
the ``AINV_DATA_DIR`` environment variable (loaded from ``.env`` locally, set by CI in GitHub
Actions), falling back to ``../ainv-data`` next to the public repo.
"""

from __future__ import annotations

import os
from datetime import date
from functools import cache
from pathlib import Path

import yaml
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "configs"

load_dotenv(REPO_ROOT / ".env", override=False)


def data_dir() -> Path:
    """Return the root of the private data repo (raw snapshots live under ``raw/``)."""
    env = os.environ.get("AINV_DATA_DIR")
    path = Path(env) if env else REPO_ROOT.parent / "ainv-data"
    return path.resolve()


def entsoe_token() -> str:
    """Return the ENTSO-E API token from the environment, or raise if it is missing."""
    token = os.environ.get("ENTSOE_API_KEY", "").strip()
    if not token or token.startswith("paste-"):
        raise RuntimeError("ENTSOE_API_KEY is not set (local: .env, CI: repository secret).")
    return token


@cache
def load_config(name: str) -> dict:
    """Load ``configs/<name>.yaml`` as a dict."""
    with open(CONFIG_DIR / f"{name}.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def price_limits(delivery_day: date | None = None) -> tuple[float, float]:
    """Return the SDAC (floor, cap) in EUR/MWh that applied on ``delivery_day``.

    With no day, the current limits are returned (used for live projection).
    """
    lim = load_config("market")["sdac_price_limits_eur_mwh"]
    if delivery_day is None:
        return float(lim["current"]["floor"]), float(lim["current"]["cap"])
    floor, cap = lim["history"][0]["floor"], lim["history"][0]["cap"]
    for entry in lim["history"]:
        if delivery_day >= date.fromisoformat(entry["from_delivery"]):
            floor, cap = entry["floor"], entry["cap"]
    return float(floor), float(cap)


def zone_eic(zone: str) -> str:
    """Return the ENTSO-E EIC code of a bidding zone such as ``DE_LU``."""
    return load_config("zones")["zones"][zone]["eic"]
