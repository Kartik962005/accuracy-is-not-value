"""Minimal ENTSO-E Transparency Platform REST client.

Fetches one *group* of series per call and returns a long DataFrame with columns
``series, zone, ts_utc, value, unit, resolution``. The XML is parsed here directly (rather
than through entsoe-py) so that every rule is visible and tested: curve type A03 compression,
resolution per period, several time series per document, and "no data" acknowledgements.

Rate limits: ENTSO-E allows 400 requests/minute; HTTP 429 bans the token for ~10 minutes.
This client spaces calls by ``MIN_INTERVAL_S``, retries only network/5xx errors a few times
with long pauses, and never retries a 429.
"""

from __future__ import annotations

import time as _time
import xml.etree.ElementTree as ET
from dataclasses import dataclass

import pandas as pd
import requests

from ainv.config import entsoe_token, zone_eic

API_URL = "https://web-api.tp.entsoe.eu/api"
MIN_INTERVAL_S = 0.5
RETRY_WAITS_S = (10, 30, 90)
TIMEOUT_S = 120

PSR_TO_SERIES = {"B16": "solar_fc", "B18": "wind_off_fc", "B19": "wind_on_fc"}


@dataclass(frozen=True)
class Group:
    """One API query that yields one or more of our series."""

    name: str
    params: dict
    domain_keys: tuple[str, ...]
    value_tag: str
    unit: str


GROUPS: dict[str, Group] = {
    "price": Group(
        "price",
        {"documentType": "A44", "contract_MarketAgreement.type": "A01"},
        ("in_Domain", "out_Domain"),
        "price.amount",
        "EUR/MWh",
    ),
    "load_fc": Group(
        "load_fc",
        {"documentType": "A65", "processType": "A01"},
        ("outBiddingZone_Domain",),
        "quantity",
        "MW",
    ),
    "wind_solar_fc": Group(
        "wind_solar_fc",
        {"documentType": "A69", "processType": "A01"},
        ("in_Domain",),
        "quantity",
        "MW",
    ),
}

SERIES_OF_GROUP = {
    "price": ["price"],
    "load_fc": ["load_fc"],
    "wind_solar_fc": ["solar_fc", "wind_on_fc", "wind_off_fc"],
}


class RateLimitedError(RuntimeError):
    """Raised on HTTP 429. The caller must stop, not retry."""


class EntsoeError(RuntimeError):
    """Raised when ENTSO-E answers with an error we cannot interpret as 'no data'."""


_last_call = [0.0]


def _fmt(ts: pd.Timestamp) -> str:
    return ts.tz_convert("UTC").strftime("%Y%m%d%H%M")


def _get(params: dict) -> bytes:
    """GET with spacing between calls and a few slow retries for transient errors."""
    for attempt in range(len(RETRY_WAITS_S) + 1):
        wait = MIN_INTERVAL_S - (_time.monotonic() - _last_call[0])
        if wait > 0:
            _time.sleep(wait)
        _last_call[0] = _time.monotonic()
        try:
            resp = requests.get(API_URL, params=params, timeout=TIMEOUT_S)
        except (requests.ConnectionError, requests.Timeout):
            if attempt == len(RETRY_WAITS_S):
                raise
            _time.sleep(RETRY_WAITS_S[attempt])
            continue
        if resp.status_code == 429:
            raise RateLimitedError("ENTSO-E rate limit hit (HTTP 429); stop for 10+ minutes.")
        if resp.status_code >= 500:
            if attempt < len(RETRY_WAITS_S):
                _time.sleep(RETRY_WAITS_S[attempt])
                continue
            raise EntsoeError(f"ENTSO-E server error HTTP {resp.status_code} after retries")
        return resp.content
    raise EntsoeError("unreachable")


def _strip_ns(root: ET.Element) -> None:
    for el in root.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]


def _duration(res: str) -> pd.Timedelta:
    return {"PT15M": pd.Timedelta(minutes=15), "PT30M": pd.Timedelta(minutes=30),
            "PT60M": pd.Timedelta(hours=1), "P1D": pd.Timedelta(days=1)}[res]


def parse_document(xml: bytes, value_tag: str) -> pd.DataFrame:
    """Parse an ENTSO-E XML document into rows ``psr, resolution, ts_utc, value, seq``.

    Returns an empty frame for an acknowledgement saying no data matched. Curve type A03
    omits a point when its value equals the previous one, so missing positions are filled
    forward up to the end of the period.
    """
    if not xml.lstrip().startswith(b"<"):
        raise EntsoeError("ENTSO-E returned a non-XML response")
    root = ET.fromstring(xml)
    _strip_ns(root)
    cols = ["psr", "resolution", "ts_utc", "value", "seq"]
    if root.tag == "Acknowledgement_MarketDocument":
        reason = " ".join((t.text or "") for t in root.iter("text"))
        if "No matching data" in reason or "no matching data" in reason.lower():
            return pd.DataFrame(columns=cols)
        raise EntsoeError(f"ENTSO-E acknowledgement: {reason.strip()}")
    rows = []
    for ts_i, ts in enumerate(root.iter("TimeSeries")):
        psr_el = ts.find("MktPSRType/psrType")
        psr = psr_el.text if psr_el is not None else None
        curve = (ts.findtext("curveType") or "A01").strip()
        seq_el = ts.find("classificationSequence_AttributeInstanceComponent.position")
        seq = int(seq_el.text) if seq_el is not None else ts_i
        for period in ts.iter("Period"):
            start = pd.Timestamp(period.findtext("timeInterval/start"))
            end = pd.Timestamp(period.findtext("timeInterval/end"))
            res = period.findtext("resolution").strip()
            step = _duration(res)
            n = int((end - start) / step)
            pts = {int(p.findtext("position")): float(p.findtext(value_tag))
                   for p in period.iter("Point")}
            last = None
            for pos in range(1, n + 1):
                if pos in pts:
                    last = pts[pos]
                elif curve != "A03" or last is None:
                    continue
                rows.append((psr, res, start + (pos - 1) * step, last, seq))
    df = pd.DataFrame(rows, columns=cols)
    if not df.empty:
        df["ts_utc"] = pd.to_datetime(df["ts_utc"], utc=True)
    return df


def _select(df: pd.DataFrame) -> pd.DataFrame:
    """Keep the finest resolution per series and one value per timestamp (lowest sequence)."""
    if df.empty:
        return df
    order = {"PT15M": 0, "PT30M": 1, "PT60M": 2, "P1D": 3}
    df = df.assign(_r=df["resolution"].map(order))
    best = df.groupby("series")["_r"].transform("min")
    df = df[df["_r"] == best].sort_values(["series", "ts_utc", "seq"])
    df = df.drop_duplicates(["series", "ts_utc"], keep="first")
    return df.drop(columns=["_r", "seq", "psr"]).reset_index(drop=True)


def fetch_group(group: str, zone: str, start: pd.Timestamp, end: pd.Timestamp,
                token: str | None = None) -> pd.DataFrame:
    """Fetch one group of series for [start, end) and return the long DataFrame.

    ``start`` and ``end`` must be timezone-aware. The result has columns
    ``series, zone, ts_utc, value, unit, resolution`` restricted to [start, end).
    """
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("start and end must be timezone-aware")
    g = GROUPS[group]
    eic = zone_eic(zone)
    params = {"securityToken": token or entsoe_token(), **g.params,
              "periodStart": _fmt(start), "periodEnd": _fmt(end)}
    for key in g.domain_keys:
        params[key] = eic
    raw = parse_document(_get(params), g.value_tag)
    if raw.empty:
        return pd.DataFrame(columns=["series", "zone", "ts_utc", "value", "unit", "resolution"])
    if group == "wind_solar_fc":
        raw["series"] = raw["psr"].map(PSR_TO_SERIES)
        raw = raw[raw["series"].notna()]
    else:
        raw["series"] = group
    out = _select(raw)
    out = out[(out["ts_utc"] >= start.tz_convert("UTC")) & (out["ts_utc"] < end.tz_convert("UTC"))]
    out = out.assign(zone=zone, unit=g.unit)
    return out[["series", "zone", "ts_utc", "value", "unit", "resolution"]].reset_index(drop=True)
