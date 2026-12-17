"""Window-level leaderboard: accuracy and value side by side, and Kendall's tau between them.

Only on-time days are used, and only days on which every model in the comparison was scored
(so all models face the same days). Capture is a ratio of sums; rMAE is mean MAE over the
naive-week model's mean MAE on the same days.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import kendalltau


def common_days(scores: pd.DataFrame, models: list[str] | None = None) -> pd.DataFrame:
    """Restrict to on-time rows on days where all ``models`` (default: all present) exist."""
    s = scores[scores["on_time"].astype(bool)]
    models = models or sorted(s["model"].unique())
    s = s[s["model"].isin(models)]
    counts = s.groupby("delivery_day")["model"].nunique()
    full = counts[counts == len(models)].index
    return s[s["delivery_day"].isin(full)]


def leaderboard(scores: pd.DataFrame, models: list[str] | None = None) -> pd.DataFrame:
    """One row per model with days, MAE, rMAE, shape metrics, capture and annualised regret."""
    s = common_days(scores, models)
    if s.empty:
        return pd.DataFrame()
    g = s.groupby("model")
    board = pd.DataFrame({
        "days": g["delivery_day"].nunique(),
        "mae": g["mae"].mean(),
        "rmse": g["rmse"].mean(),
        "spearman": g["spearman"].mean(),
        "cheap_hit": g["cheap_hit"].mean(),
        "dear_hit": g["dear_hit"].mean(),
        "capture": g["realised_eur"].sum() / g["oracle_eur"].sum(),
        "regret_eur_per_mw_year": g["regret_eur"].mean() * 365.0,
    })
    if "naive_week" in board.index:
        board["rmae"] = board["mae"] / board.loc["naive_week", "mae"]
    board["rank_accuracy"] = board["mae"].rank(method="min").astype(int)
    board["rank_value"] = board["regret_eur_per_mw_year"].rank(method="min").astype(int)
    return board.sort_values("rank_value")


def tau(board: pd.DataFrame) -> float:
    """Kendall's tau between the MAE ranking and the regret ranking (1 = identical order)."""
    if len(board) < 3:
        return float("nan")
    return float(kendalltau(board["mae"], board["regret_eur_per_mw_year"]).statistic)


def tau_over_time(scores: pd.DataFrame, min_days: int = 7) -> pd.DataFrame:
    """Kendall's tau on the expanding window ending at each day (for the rank-flip chart)."""
    s = common_days(scores)
    days = sorted(s["delivery_day"].unique())
    out = []
    for i in range(min_days, len(days) + 1):
        b = leaderboard(s[s["delivery_day"].isin(days[:i])])
        out.append({"delivery_day": days[i - 1], "days": i, "tau": tau(b)})
    return pd.DataFrame(out)


def as_records(board: pd.DataFrame) -> list[dict]:
    """JSON-friendly records with NaN turned into None."""
    b = board.reset_index().rename(columns={"index": "model"})
    return [{k: (None if isinstance(v, float) and np.isnan(v) else v) for k, v in r.items()}
            for r in b.to_dict(orient="records")]
