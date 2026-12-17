# Study note — Website

Files: `src/ainv/site/build.py`, `templates/*.html`, `static/{style.css,site.js}`
Test: `test_score_and_site_have_no_prices` in `tests/test_pipeline.py`

## How it is built
`python -m ainv.site.build` reads only `forecasts/`, `schedules/` and `scores/` (never the private
data repo), writes small JSON files to `_site/data/` and renders five Jinja2 pages. Chart.js draws
the charts in the browser. The `score` workflow deploys `_site/` to GitHub Pages.

| Page | Shows |
|---|---|
| Tomorrow (`index.html`) | latest sealed forecasts (all models), seal time, hash, headline τ |
| Leaderboards | live / pilot / retrospective tables: MAE, rMAE, shape, capture, regret, both ranks; rank-flip slope chart; τ over time with the 0.6 line |
| Battery replay | each model's net schedule (MW) for a chosen day + that day's capture |
| Methods, About | protocol, licence, downloads |

## The no-price guarantee
1. The builder never opens raw data, so actual prices cannot reach it.
2. Scores are daily aggregates only (no per-quarter-hour errors or revenue).
3. The test builds a site from synthetic data and fails if any JSON has a forbidden key
   (`actual`, `price_actual`, …) or any list of ≥ 92 numbers equal to the actual curve.
