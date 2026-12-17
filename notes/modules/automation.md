# Study note — Daily automation (collect, seal, score, backtest)

Files: `src/ainv/pipeline/{collect,daily,backtest}.py`, `.github/workflows/*.yml`
Tests: `tests/test_pipeline.py`, `tests/test_collect.py`

## The four workflows
| Workflow | When (UTC) | Steps |
|---|---|---|
| `collect` | every 30 min 05–11:30, hourly 12:15–22:15 | check out public + private repo → resumable backfill (≤20 min) → live snapshots for yesterday..tomorrow → commit to `ainv-data` → once-a-day heartbeat commit in public repo |
| `forecast` | every 20 min 08:00–09:40 | collect → `daily forecast` acts only 10:00–10:55 Brussels and only if tomorrow is unsealed → commit `forecasts/` + `schedules/` |
| `score` | 13:00, 19:00 | collect → score each sealed, unscored day whose prices are complete → commit `scores/daily.csv` → build site → deploy Pages |
| `tests` | every push | ruff + pytest |

All share the concurrency group `ainv-pipeline`, so two jobs never push at the same time.

## Sealing
`seal()` writes `forecasts/YYYY/MM/DD.csv` (one column per model, real 92/96/100 quarter-hours),
`DD.json` (issue time, cutoff, phase, models, errors, package versions, code commit) and
`DD.sha256` (hashes of both). It refuses to overwrite. On time = the git commit that first added
the CSV is before 12:00 Brussels on the issue day; late days are kept but excluded from leaderboards.

## Phases
`pilot` = sealed before the live start (1 Mar 2027); `live` = from then; `retrospective` =
walk-forward backtest on past days with the historical data vintage.

## Why the cron fires at several times
GitHub cron is UTC and can run late. Brussels 10:00 is 09:00 UTC in winter and 08:00 UTC in summer;
firing every 20 min across both hours gives 2–3 chances per season, and the job checks the real
Brussels time itself.

## Keep-alive
GitHub disables schedules after 60 days without repo activity; the daily heartbeat (and, from the
first seal, the forecast commits) prevent this.
