# Study note — Wave-1 models, projection, metrics

Files: `src/ainv/features/history.py`, `src/ainv/models/*.py`, `src/ainv/eval/{metrics,aggregate}.py`
Tests: `tests/test_models_metrics.py`

## The common shape
Every model answers: *given everything known on issue day D, what are the 96 slot prices of D+1?*
`History` holds prices up to the **end of D** (no D+1 prices, `test_no_future_prices`) and
fundamental forecasts up to D+1. Trainable models refit **weekly**: they are fitted on target days
up to the latest Sunday ≤ D (`refit_anchor`), then predict with the newest lags.

| # | Model | Features | Notes |
|---|---|---|---|
| 1 | naive_d1 | day D's 96 prices | baseline |
| 2 | naive_week | day D+1−7 | the rMAE denominator |
| 3 | ols | same-slot price D and D−6 (lag 1, lag 7), 96 slot dummies, annual and weekly sin/cos | its daily mean is the level L̂ for DFL anchoring later |
| 4 | histgb | lags 1, 2, 7 (same slot), day-D mean/min/max, slot, weekday, month | 300 trees, lr 0.05 (provisional) |
| 5 | lear | per slot: LASSO-LARS with AIC on asinh((p − median)/MAD) of days D, D−1, D−6 (all 96 slots each) + weekday dummies | up to 728 days; ~17 months at launch |
| 6 | ew3 | mean of projected 3, 4, 5 | the H3 benchmark |
| 7 | histgb_fund | model 4 + load, wind+solar, residual load (slot + daily mean), holiday | "fundamentals" benchmark |

**Projection.** Every forecast is clipped to the SDAC limits (−600, +4000 €/MWh) before use or averaging.

**Provisional settings.** You decided not to contact Mukherjee & Panda, so their exact
hyperparameters are approximated. This is a documented deviation for the preregistration.

## Why asinh in LEAR?
asinh(x) ≈ x near 0 and ≈ ±ln(2|x|) for large |x|, so spikes and negative prices are tamed without
the log's problem at p ≤ 0. Predictions are mapped back with sinh.

## Metrics (per day)
MAE, RMSE, Spearman, Pearson, cheap-hit / dear-hit (overlap of the 8 cheapest / dearest QHs),
spread error, plus realised/oracle/regret from the battery. rMAE = MAE ÷ naive-week MAE.

## Leaderboard and τ
`leaderboard` uses only on-time days where **every** model was scored, ranks by mean MAE
(accuracy) and by mean regret (value), and reports Kendall's τ between the two orderings.
Worked example: 3 models with MAE order A < B < C and regret order C < A < B: pairs (A,B) agree,
(A,C) and (B,C) disagree → τ = (1 − 2)/3 = −0.33.
