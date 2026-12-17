"""Projection onto the market's price limits.

Every forecast is clipped to the SDAC [floor, cap] before it is used or averaged
(Mukherjee & Panda project onto India's limits; we use the SDAC limits).
"""

from __future__ import annotations

from datetime import date

import numpy as np

from ainv.config import price_limits


def project(values: np.ndarray, day: date | None = None) -> np.ndarray:
    """Clip prices to the SDAC limits in force on ``day`` (current limits if None)."""
    floor, cap = price_limits(day)
    return np.clip(np.asarray(values, dtype=float), floor, cap)


def anchor(values: np.ndarray, level: float) -> np.ndarray:
    """Shift a daily curve so its mean equals ``level`` (keeps the shape, fixes the level)."""
    v = np.asarray(values, dtype=float)
    return v - v.mean() + level
