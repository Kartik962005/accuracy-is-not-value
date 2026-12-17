# Technical specification — Accuracy Is Not Value – Live

Claude Code builds from this file. Kartik checks what was built against it.
Source: the build plan of 8 Dec 2026. Any change to this spec after preregistration #1
(25 Feb 2027) must match a dated OSF amendment.

**Research question.** In Europe's 15-minute day-ahead market, does ranking forecasts by accuracy
pick the same models as ranking them by battery value? And does a decision-focused model beat a
simple equal-weight average of statistical forecasts (replication of Mukherjee & Panda, 2026)?

---

## 1. Data

All data from the ENTSO-E Transparency Platform REST API, `https://web-api.tp.entsoe.eu/api`,
via `entsoe-py` (`EntsoePandasClient`, timezone-aware start/end). Token in env var
`ENTSOE_API_KEY` (local: `.env`, CI: GitHub secret).

| Series | ENTSO-E item | API codes | Use | Free to re-use? |
|---|---|---|---|---|
| Day-ahead prices | 12.1.D | documentType A44, contract_MarketAgreement.type A01 | Target, price lags | **No** – never publish |
| Day-ahead total load forecast | 6.1.B | A65, processType A01 | Feature | Yes (CC BY 4.0), with credit |
| Day-ahead wind & solar forecast | 14.1.D | A69, processType A01; psrType B16 solar, B18 wind offshore, B19 wind onshore | Feature | Treat as not free |
| Actual total load | 6.1.A | A65, processType A16 | Sanity checks only | No |
| Actual generation per type | 16.1.B/C | A75, processType A16 | Sanity checks only | No |

Zones (EIC): DE-LU `10Y1001A1001A82H` (primary, entsoe-py `DE_LU`); NL `10YNL----------L`;
FR `10YFR-RTE------C` (optional).

### 1.1 Timing (Europe/Brussels)
1. Day D morning: forecast job fetches inputs and forecasts delivery day D+1.
2. **11:00 — data cutoff.** Only rows fetched before this may be used.
3. 12:00 — SDAC gate closes for D+1.
4. Early afternoon — D+1 prices published.
5. Afternoon — score job scores D+1.

In January 2027, log the time each D+1 feature series first appears. Use a series as a feature
only if it reliably arrives before 11:00.

### 1.2 Resolution and clock changes
- Prices are 15-minute (PT15M) from delivery day 1 Oct 2025; earlier data is PT60M. Read the
  resolution from each period.
- A CET delivery day starts at 23:00 UTC the previous day in winter, 22:00 UTC in summer.
- Clock-change days have 92 (spring) or 100 (autumn) quarter-hours: 26 Oct 2025 (100),
  29 Mar 2026 (92), 25 Oct 2026 (100), 28 Mar 2027 (92, live window), 31 Oct 2027 (100).
- Store everything in UTC; use Europe/Berlin only to define delivery days.

### 1.3 Snapshot store (point-in-time rule)
Every fetch writes one Parquet file to the **private** repo `ainv-data`:
`raw/{series}/{zone}/delivery=YYYY-MM-DD/fetched=YYYYMMDDTHHMMSSZ.parquet`
Columns: `series, zone, ts_utc, value, unit, resolution, fetched_at_utc`.

As-of read (DuckDB):
```sql
SELECT ts_utc, value
FROM read_parquet('raw/load_fc/DE_LU/**/*.parquet', hive_partitioning = true)
WHERE fetched_at_utc < $cutoff_utc
QUALIFY row_number() OVER (PARTITION BY ts_utc ORDER BY fetched_at_utc DESC) = 1;
```
Backfill 1 Oct 2025 → today once, labelled `vintage = "historical_latest"`. From January 2027,
daily snapshots are true pre-gate vintages.

### 1.4 Rate limits
400 requests/min/token; above that HTTP 429 and a ~10-minute ban. One series per call, pause
between calls, exponential back-off, never retry in a tight loop.

### 1.5 Quality checks (every run)
- Points per delivery day = 96 (92/100 on clock-change days). 200 OK ≠ complete.
- No duplicate timestamps, no gaps.
- Resolution PT15M for every delivery day from 1 Oct 2025.
- Prices inside SDAC harmonised limits (stored in `configs/market.yaml`).
- Any failure → entry in a `data_issues` log; the day is flagged on the site.

---

## 2. Models

| # | Model | Description | Library | Retrain | Live from |
|---|---|---|---|---|---|
| 1 | Naive-D−1 | Tomorrow = latest known day's prices | — | — | 1 Mar 2027 |
| 2 | Naive-week | Tomorrow = same weekday one week earlier | — | — | 1 Mar |
| 3 | OLS | Previous-day and week-ago same quarter-hour, QH dummies, seasonal sin/cos | scikit-learn | Weekly, all data | 1 Mar |
| 4 | HistGB | Gradient boosting on lagged prices, QH, day of week, month | `HistGradientBoostingRegressor` | Weekly | 1 Mar |
| 5 | LEAR | One LASSO per QH on asinh prices, AIC selection | `LassoLarsIC` | Weekly, up to 728 days | 1 Mar |
| 6 | EW3 | Equal-weight mean of 3, 4, 5 after projection | — | — | 1 Mar |
| 7 | HistGB-fundamentals | Model 4 + load, wind, solar forecasts, residual load, holiday flag | scikit-learn | Weekly | 1 Mar |
| 8 | Chronos-2 | Zero-shot on price history | official package | — | 1 Mar |
| 9 | Chronos-2 + covariates | + load, wind, solar if supported | official package | — | 1 Mar |
| 10 | TimesFM 2.5 | Zero-shot on price history | official package | — | 1 Mar |
| 11 | NHITS | Deep model | neuralforecast | Every 28 days | 1 May 2027 |
| 12 | DFL-V3 | Linear, trained on SPO+ decision loss, anchored + projected | own PyTorch | Every 28 days | 1 May |
| 13 | DFL-V4 | MLP (1 hidden layer, 32 units), MSE pre-train then SPO+, anchored + projected | own PyTorch | Every 28 days | 1 May |

- Models 1–6, 12, 13 follow Mukherjee & Panda (2026) exactly; copy their hyperparameters.
- **Projection** (`models/projection.py`): every forecast is clipped to the SDAC floor/cap before
  use or averaging.
- **Planned deviation:** LEAR has ~17 months of 15-min history at launch, not 728 days.
- **Model 7 features:** day-ahead load forecast (96 values + daily mean), wind+solar forecast
  (96 + daily mean), residual load = load − wind − solar, German public-holiday flag (`holidays`).
- **Foundation models:** fixed context of 28 days (2,688 QH), horizon 96/92/100, CPU inference,
  cached weights; log package version and model revision with every forecast.
- Horizon H always equals the number of quarter-hours in the delivery day.

---

## 3. Battery simulator (`battery/`)

| Parameter | Primary (locked in prereg #1) | Secondary |
|---|---|---|
| Power P | 1 MW | 1 MW |
| Energy B | 4 MWh | 2 MWh |
| Round-trip efficiency | 0.85; ηc = ηd = √0.85 ≈ 0.922 | same |
| State of charge | 0 ≤ x ≤ B; x₀ = x_H = 0 | same |
| Wear cost | Rs 1,062.5 per MWh cycled → € at ECB rate on prereg date, split buy/sell | same |
| Trading fee | per-MWh per side (M&P: Rs 20/MWh) → € | same |
| Cycle cap | none | none |
| Δ | 0.25 h | 0.25 h |

**LP.** Charge cₜ, discharge dₜ (MW), SoC xₜ (MWh), price πₜ (€/MWh), ωb/ωs per-MWh buy/sell costs.

maximise  J(π, z) = Δ Σₜ πₜ (dₜ − cₜ) − Δ Σₜ (ωs dₜ + ωb cₜ)

s.t.  xₜ = xₜ₋₁ + Δ(ηc cₜ − dₜ/ηd),  0 ≤ cₜ, dₜ ≤ P,  0 ≤ xₜ ≤ B,  x₀ = x_H = 0

**SciPy implementation.** Variable vector [c (H), d (H), x (H)]; `linprog` minimises, so cost =
Δ(π + ωb) for c, −Δ(π − ωs) for d, 0 for x; one equality row per QH (x₀ = 0 folded into row 1);
bounds c, d ∈ [0, P], x ∈ [0, B], x_H ∈ [0, 0]; `linprog(..., method="highs")` with sparse matrices.

**Per model per day:** schedule (LP on forecast); realised profit (schedule × actual prices);
oracle profit (LP on actual prices). Regret = oracle − realised. Capture = Σ realised ÷ Σ oracle
(ratio of sums). Annualised regret (€/MW-year) = mean daily regret × 365 ÷ P.

**Pitfalls.** (1) Simultaneous charge/discharge under negative prices → re-solve that day as MILP
(`scipy.optimize.milp`) with binary uₜ: cₜ ≤ P·uₜ, dₜ ≤ P·(1−uₜ); compute M&P Lemma 1 threshold;
log frequency. (2) Ties → fixed solver and settings. (3) Price-taker assumption. (4) Day-ahead
only. (5) Units: MW × h = MWh; €/MWh × MWh = €.

---

## 4. Decision-focused learning: anchored SPO+ (`models/dfl_spo.py`)

Loss (profit form, M&P): ℓ(p̂, p) = Π*(2p̂ − p) − 2J(p̂, z*) + Π*(p)
Subgradient: ∇ = 2Δ (q(z̃) − q(z*)), q(z) = d − c, z̃ = argmax at prices 2p̂ − p.
Must hold: ℓ = 0 when p̂ = p; ℓ ≥ 0 always.

**Anchoring + projection (M&P Algorithm 1).** ũ = u − ū·1 + L̂·1 (L̂ = OLS daily level);
p̂ = clip(ũ, floor, cap). Total loss = SPO+(p̂, p) + (λ/H)‖p̂ − p‖². Gradient = SPO+ subgradient +
(2λ/H)(p̂ − p), zero on clipped QHs, then mean-centred (autograd does this if anchor/clip are
PyTorch ops).

**Training.** Adam; refit every 28 days on all past data; batches of 16 days; 150 steps/refit;
grid λ ∈ {0.1, 1}, lr ∈ {3e-4, 1e-3, 3e-3}; 3 seeds per chosen setting; V4 pre-trained on MSE.
Tune on validation window only; lock in prereg #2.

**Code steps.** Precompute p, z*, Π*(p) per day → `spo_plus(p_hat, p, z_star)` in NumPy →
`torch.autograd.Function` wrapper → anchor/clip/MSE in PyTorch → training loop logging train
loss, validation regret, daily level error → tests → optional PyEPO cross-check.

---

## 5. Metrics and statistics (`eval/`)

- **Accuracy:** MAE, RMSE, rMAE = MAE ÷ naive-week MAE. No MAPE.
- **Shape:** Spearman and Pearson correlation of forecast vs actual curve; cheap-hit rate (overlap
  of the 8 cheapest QHs), dear-hit rate (8 dearest); spread error (|forecast max−min − actual max−min|).
- **Value:** realised, oracle, regret, capture.
- **Diebold–Mariano:** daily mean loss differences, Newey–West HAC variance (~7 lags); cross-check
  vs epftoolbox.
- **Circular block bootstrap:** 7-day blocks, 4,000 resamples.
- **Kendall's τ:** MAE ranking vs regret ranking (`scipy.stats.kendalltau`) + bootstrap CI.
- **Holm correction** across DM pairs (secondary).

**Decision rules.**
- **H1:** τ(MAE rank, regret rank) over the 10 wave-1 models < 0.6 and upper 95% CI < 1.
- **H2:** per day, correlate regret with MAE across models and with the best pre-chosen shape
  metric; average over days; shape |corr| larger and bootstrap CI of difference excludes 0.
- **H3:** whole 95% CI of (DFL-V4 regret − EW3 regret) > −m, m = 1% of oracle profit. Report V3 too.
- **H4 (exploratory):** foundation models' value rank vs accuracy rank relative to model 7.

| Window | Dates | Use |
|---|---|---|
| Warm-up | 1 Oct – 31 Dec 2025 | First fits |
| Validation | 1 Jan – 30 Jun 2026 | Tuning only |
| Retrospective test | 1 Jul 2026 – 28 Feb 2027 | Secondary evidence |
| Live wave 1 | from 1 Mar 2027 | H1, H2, H4 (cut-offs 30 Jun, 30 Sep) |
| Live wave 2 | from 1 May 2027 | H3 (same cut-offs) |

---

## 6. Website (`site/`)

Static site on GitHub Pages, rebuilt after every score run. `site/build.py` reads `forecasts/`,
`schedules/`, `scores/` → small JSON + Jinja2 templates; Chart.js in the browser.
Pages: Home (tomorrow's forecasts, seal time, hash, headline line, last run), Leaderboards,
Rank flip (slope chart, τ over time with band), Battery replay (schedules + capture %, no prices),
Methods, Downloads (CC BY 4.0), About. Footer credits "ENTSO-E Transparency Platform".
**Never on the site:** actual prices, per-QH errors or revenue. `test_site_no_prices` scans the JSON.

---

## 7. Automation (`.github/workflows/`)

| Workflow | Triggers (UTC) | Does |
|---|---|---|
| forecast.yml | every 20 min, 08:00–09:40 | Acts only if Brussels time 10:00–10:55 and today not sealed. Fetch → snapshot to private repo → features as of 11:00 → run live models → schedules → write `forecasts/YYYY/MM/DD.csv` + `.sha256` → commit & push |
| score.yml | 13:00, retry 19:00 | Fetch D+1 prices (private) → accuracy, shape, value → append aggregates to `scores/` → rebuild & deploy site |
| weekly.yml | Sunday 20:00 | Weekly refits; 28-day refits when due; bootstrap CIs; τ over time |
| tests.yml | every push / PR | ruff + pytest + `tools/kg_check.py` on PRs |

Secrets: `ENTSOE_API_KEY`, `DATA_REPO_TOKEN` (fine-grained, read/write on `ainv-data` only, with
expiry). One shared concurrency group. Cache pip packages and model weights. `ubuntu-latest`.
Late/missed day → marked missing, never backfilled. Optional: OpenTimestamps on each hash.

---

## 8. Required tests

| Test | Proves |
|---|---|
| test_cutoff | Features for D+1 use only rows fetched before 11:00 Brussels on D |
| test_no_future_prices | Price lags never include D+1 or later |
| test_clock_change | 92/100-QH days flow through features, models, LP, scoring (29 Mar 2026, 25 Oct 2026) |
| test_points_per_day | Every delivery day has the expected point count |
| test_lp_toy | 4-slot problem matches hand solution |
| test_lp_flat | Flat prices → no trades |
| test_oracle_bound | Oracle ≥ realised for random forecasts |
| test_limits | Power and SoC limits hold; day ends empty |
| test_lp_vs_milp | LP and MILP agree when no simultaneous operation |
| test_spo_zero | SPO+ = 0 at p̂ = p; never negative |
| test_spo_grad | Gradient shape right; one step lowers loss on toy |
| test_projection | Inside limits; anchored mean = L̂ when nothing clipped |
| test_metrics | Known answers on toy arrays |
| test_dm | Matches epftoolbox on a fixed example |
| test_bootstrap | Reproduces known interval with fixed seed |
| test_site_no_prices | Built JSON has no actual-price / per-QH error fields |
| test_sealed_unchanged | No sealed file changed after first commit |
| tools/kg_check.py | Every function in `src/` has ≥ 1 `# KG:` comment |

---

## 9. Module build order

| Month | Module (branch `module/<name>`) |
|---|---|
| Dec 2026 | `scaffold` — pyproject.toml, tests.yml, tools/kg_check.py, tools/hooks/pre-push, a script that fetches one day of DE-LU prices and checks 96 values |
| Jan 2027 | `entsoe-client`, `snapshot-asof`, `calendar-checks`, backfill, snapshot workflow, `naive` |
| Feb 2027 | `battery-lp`, `stat-models` (OLS, HistGB, LEAR, EW3, projection), `fundamentals`, `foundation-models`, retrospective run, dry run |
| Mar 2027 | `score-job`, `site-v1`, EnergyBench PR |
| Apr 2027 | `spo-plus`, `dfl-train`, `nhits`, `shape-metrics`, rank-flip & replay pages |
| Jun 2027 | `stats` (DM, bootstrap, τ, H2) |
| Jul 2027 | `docker-reproduce` |
| Aug 2027 | EnergyBench value-scoring PR |
