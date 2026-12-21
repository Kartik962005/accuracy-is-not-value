# Guidebook — Accuracy Is Not Value – Live

> **What this file is.** The plain-English manual for the whole project: what it is, how it
> works, what to do next, which accounts and links you need, what every folder and tool is for,
> and what has been built so far. It is a **living document**: Claude Code updates §3, §8, §10
> and §12 in every module branch (this rule is in `CLAUDE.md`). If something here is out of date,
> say "update the guidebook".
>
> Last updated: 17 Dec 2026 (build phase 1)

**Contents**
1. [What this project is](#1-what-this-project-is)
2. [How it works: one day in the life](#2-how-it-works-one-day-in-the-life)
3. [Status board](#3-status-board)
4. [What to do now (step by step)](#4-what-to-do-now-step-by-step)
5. [Accounts and links](#5-accounts-and-links)
6. [How everything is linked together](#6-how-everything-is-linked-together)
7. [Folder map](#7-folder-map)
8. [Tools and libraries](#8-tools-and-libraries)
9. [How we build](#9-how-we-build)
10. [Module register](#10-module-register)
11. [Glossary](#11-glossary)
12. [Change log](#12-change-log)

---

## 1. What this project is

**In one sentence:** a public website that, every morning before Europe's 12:00 power auction,
forecasts Germany's 96 quarter-hour electricity prices for tomorrow with up to 13 models, lets a
simulated battery trade on each forecast, and ranks the models twice — by accuracy and by money.

**The question.** Is the most *accurate* forecast also the most *profitable* one? Your first paper
(ICAIGE'26) found that more accurate stock-signal models did not earn more. This project tests
whether that holds in a market where the decision is physical: a battery buying cheap and selling
dear in the 15-minute day-ahead auction.

**Why a forecast can be accurate but useless.** A battery only cares *which* quarter-hours are
cheapest and dearest. A forecast that is €20 too high all day has a big error but picks the same
hours — it earns the same. A forecast with a small error that puts the evening peak an hour late
buys and sells at the wrong times — it loses money.

**The four hypotheses** (locked on OSF before any live result exists):

| | Short name | Claim |
|---|---|---|
| H1 | Accuracy ≠ value | Accuracy ranking and money ranking disagree: Kendall's τ < 0.6 |
| H2 | Shape beats level | Curve-shape metrics explain daily battery profit better than MAE |
| H3 | Replication | A decision-focused model does **not** beat EW3, a simple average of 3 statistical models (as Mukherjee & Panda found in India) |
| H4 | Exploratory | Foundation models (Chronos-2, TimesFM) rank higher on value than on accuracy |

**What makes it stronger than existing GitHub projects:** preregistration, live sealed forecasts
(no hindsight), 15-minute shape metrics, a live replication of Mukherjee & Panda (2026), and a
model contributed to the EnergyBench live benchmark.

**Key dates**

| Date | Milestone |
|---|---|
| Dec 2026 | Set-up, accounts, practice module |
| 25 Feb 2027 | Preregistration #1 locked (H1, H2, H4) |
| 1 Mar 2027 | Live sealed forecasts start (models 1–10) |
| 25 Apr 2027 | Preregistration #2 locked (H3, models 11–13) |
| 1 May 2027 | Models 11–13 go live |
| 31 Jul 2027 | arXiv preprint v1 + Zenodo DOI |
| late Aug 2027 | Climate Change AI workshop (NeurIPS) submission |
| mid-Sep 2027 | ACM e-Energy 2028 submission |
| 31 Oct 2027 | Release v1.0 + preprint v2 |

---

## 2. How it works: one day in the life

```
Day D (Brussels time)
──────────────────────────────────────────────────────────────────────────────
 ~10:00  forecast.yml wakes up (GitHub Actions)
         ├─ fetches load / wind / solar forecasts + latest prices from ENTSO-E
         ├─ saves a timestamped snapshot to the PRIVATE repo  ainv-data
         ├─ builds features using only rows fetched before 11:00   ← no hindsight
         ├─ runs every live model → 96 prices for tomorrow (D+1)
         ├─ solves the battery LP for each forecast → charge/discharge schedule
         └─ writes forecasts/YYYY/MM/DD.csv + its SHA-256 hash, commits, pushes  ← "sealed"
  11:00  DATA CUTOFF
  12:00  AUCTION GATE CLOSES for D+1
 ~13:00  D+1 prices are published
 14:00+  score.yml
         ├─ fetches the real D+1 prices (into the PRIVATE repo only)
         ├─ scores each model: accuracy (MAE…), shape (correlation, hit rates), value (€)
         ├─ appends DAILY AGGREGATES to scores/   (never per-quarter-hour errors)
         └─ rebuilds the website (GitHub Pages)
Sunday   weekly.yml refits models, recomputes confidence intervals and τ
```

**Public vs private.** The public repo holds code, sealed forecasts, battery schedules and
aggregate scores. Real prices live only in the private repo, because ENTSO-E day-ahead prices are
not free to republish — and forecast minus error equals price, so per-quarter-hour errors are
never published either.

---

## 3. Status board

*Claude Code updates this after every change.*

**Phase:** Build (Dec 2026). Claude Code builds and commits everything; data collects itself.
**Next step:** finish §4: add the `ENTSOE_API_KEY` secret, give the token access to `ainv-data`,
and put a first commit (a README) in `ainv-data`. Then run `collect` again.

| Area | Status |
|---|---|
| Accounts: ENTSO-E token (tested), GitHub repos, `gh` login | ✅ done (9–17 Dec 2026) |
| Python env (uv), pinned packages, ruff, pytest | ✅ done (17 Dec 2026) |
| Data pipeline: ENTSO-E client, snapshots, as-of reads, calendar, quality checks | ✅ built + tested |
| Automatic collection (`collect.yml`, every 30–60 min, incl. one-off backfill) | ✅ built — starts once §4 is done |
| Battery LP + MILP fallback + oracle | ✅ built + tested (hand-solved toy = 16.25 €) |
| Wave-1 models: naive D−1, naive week, OLS, HistGB, LEAR, EW3, HistGB-fundamentals | ✅ built + tested |
| Daily seal job (`forecast.yml`) and score job (`score.yml`) | ✅ built + tested end-to-end |
| Website (GitHub Pages): tomorrow, leaderboards, rank flip, replay, methods, about | ✅ built — goes live once §4 is done |
| Retrospective backtest (1 Jan – 16 Dec 2026, 350 days) | ✅ done on real data — results below |
| Foundation models: Chronos-2, Chronos-2 + covariates, TimesFM 2.5 (pinned weights, CPU) | ✅ built + tested (18 Dec 2026) |
| Statistics: Diebold–Mariano (HAC), block bootstrap, τ interval (H1), within-day test (H2), Holm | ✅ built + tested |
| Decision-focused models (anchored SPO+ DFL-V3/V4), NHITS | ✅ built + tested (18 Dec 2026); λ and learning rate tuned on validation only |
| Website shows H1/H2/H3 verdicts with intervals | ✅ built (18 Dec 2026) |
| Preregistration #1 on OSF | ⬜ you, before 25 Feb 2027 (needs your OSF account) |
| Your one-time GitHub setup (§4) | 🟡 pushed, Pages on, `DATA_REPO_TOKEN` set (21 Dec 2026); still to do: `ENTSOE_API_KEY` secret, token access to `ainv-data`, first commit in `ainv-data` |

**Results so far (retrospective, exploratory — not preregistered evidence).** 350 past days
(1 Jan – 16 Dec 2026), all 13 models, inputs from the historical data vintage. Full numbers:
`scores/retrospective/daily.csv`. Intervals are 95% block-bootstrap intervals.

| Test | Validation, Jan–Jun 2026 (181 days) | Retro test, Jul–Dec 2026 (169 days) |
|---|---|---|
| **H1** τ, wave-1 models (10) — needs τ < 0.6 | 0.867 [0.73, 0.91] → not met | 0.778 [0.51, 0.82] → not met |
| τ over all 13 models (descriptive) | 0.846 | 0.590 |
| **H2** \|corr(regret, Pearson)\| − \|corr(regret, MAE)\| | +0.20 [+0.14, +0.27] → shape wins | +0.16 [+0.11, +0.22] → shape wins |
| **H3** DFL-V4 − EW3 regret (€/day); holds if all > −m | +17.7 [+10.5, +25.9], m = 4.0 → holds | +5.1 [+0.3, +9.4], m = 4.8 → holds |
| DM test on regret, DFL-V4 vs EW3 / DFL-V3 vs EW3 | p < 0.001 / p = 0.001 (EW3 better) | p = 0.03 / p = 0.008 (EW3 better) |
| **H4** foundation models vs HistGB-fundamentals (rank accuracy → value) | Chronos-2+cov 1→1, Chronos-2 3→3, TimesFM 5→5; HGB-fund 2→2 | Chronos-2+cov 1→1, Chronos-2 3→3, TimesFM 4→7; HGB-fund 2→2 |

Leaderboard, Jul–Dec 2026 (accuracy rank → value rank, share of the oracle profit captured):

| Model | Accuracy → value | Capture | | Model | Accuracy → value | Capture |
|---|---|---|---|---|---|---|
| Chronos-2 + covariates | 1 → 1 | 94.8% | | LEAR | 5 → 8 | 88.1% |
| HistGB-fundamentals | 2 → 2 | 94.0% | | naive week | 13 → 9 | 87.1% |
| Chronos-2 | 3 → 3 | 90.3% | | HistGB | 8 → 10 | 86.9% |
| EW3 | 6 → 4 | 90.1% | | OLS | 11 → 11 | 85.8% |
| DFL-V4 | 9 → 5 | 89.1% | | NHITS | 7 → 12 | 85.7% |
| DFL-V3 | 10 → 6 | 88.7% | | naive D−1 | 12 → 13 | 81.7% |
| TimesFM 2.5 | 4 → 7 | 88.3% | | | | |

- **Rank flips seen:** DFL-V4 is the 9th most accurate model but 5th on money, and naive-week is
  last on accuracy but 9th on money: decision-focused training changes *what* a model gets right.
  TimesFM goes the other way (4th → 7th). LEAR is more accurate than EW3 but earns less.
- **H3 replicates Mukherjee & Panda:** the decision-focused models beat most single models on value
  but still earn *less* than the plain EW3 average in both windows.
- **Best model on both:** Chronos-2 with load/wind/solar forecasts, then HistGB-fundamentals. Both
  use tomorrow's fundamentals; the historical vintage of those forecasts may include post-gate
  revisions, and we cannot rule out that 2026 prices were in the foundation models' pre-training
  data, so only the sealed live days count as evidence.
- **NHITS is weak** (7th accuracy, 12th value) with its provisional settings.
- **Implication for preregistration #1:** lock **Pearson** as H2's shape metric (chosen on
  validation). H1 at τ < 0.6 looks unlikely to be met; report it either way.

**Open items that need a real value before preregistration** (marked *provisional* in configs):

| Item | Where | Status |
|---|---|---|
| EUR/INR rate for battery costs | `configs/battery.yaml` | provisional: ECB 16 Dec 2026 = 98.5785; re-set on the prereg date |
| Mukherjee & Panda exact hyperparameters (OLS, HistGB, LEAR, DFL) | `src/ainv/models/*.py` | provisional defaults; you chose not to email for the replication package |
| DFL λ and learning rate | `configs/dfl.yaml` | ✅ chosen on validation (Jan–Jun 2026): λ = 0.1, lr = 1e-3 for both V3 and V4 (grid in `scores/retrospective/dfl_tuning.csv`); lock in preregistration #2 |
| NHITS settings (pooling 8/4/1, 800 steps) | `src/ainv/models/nhits.py` | provisional defaults; written in PyTorch instead of neuralforecast (documented deviation) |
| SDAC price limits | `configs/market.yaml` | ✅ −600 / +4000 €/MWh (checked 17 Dec 2026, ACER 02/2026) |

---

## 4. What to do now (step by step)

### One-time GitHub setup (about 10 minutes) — then everything runs by itself

Run each command in a terminal **in the project folder**.

**1. Create the token that lets GitHub Actions write to your private data repo.**
Open <https://github.com/settings/personal-access-tokens/new> and fill in:
- *Token name:* `ainv-data-writer` · *Expiration:* 1 year (put a reminder in your calendar)
- *Repository access:* **Only select repositories** → `ainv-data`
- *Permissions → Repository permissions → Contents:* **Read and write**
- Click **Generate token** and copy it. Don't paste it into the chat.

**2. Store the two secrets in the public repo.** Each command asks you to paste a value:
```powershell
gh secret set DATA_REPO_TOKEN
```
(paste the token from step 1)
```powershell
gh secret set ENTSOE_API_KEY
```
(paste your ENTSO-E token, the same one as in `.env`)

**3. Turn on the website (GitHub Pages, served by Actions).**
```powershell
gh api -X POST repos/Kartik962005/accuracy-is-not-value/pages -f build_type=workflow
```

**4. Push the code** (this also switches on the schedules):
```powershell
git push -u origin main
```

**5. Start the first collection now** (it also does the one-off history download):
```powershell
gh workflow run collect
```
Check it in the *Actions* tab: <https://github.com/Kartik962005/accuracy-is-not-value/actions>.
A green tick means the data repo now has snapshots.

**What then happens automatically, every day, with no action from you:**

| Time (UTC) | Workflow | What it does |
|---|---|---|
| every 30 min 05:00–11:30, hourly 12:15–22:15 | `collect` | saves new snapshots to `ainv-data` |
| every 20 min 08:00–09:40 | `forecast` | between 10:00 and 10:55 Brussels: seals tomorrow's forecasts |
| 13:00 and 19:00 | `score` | scores sealed days, rebuilds and deploys the website |
| every push | `tests` | lint + all tests |

GitHub emails you if a workflow fails. Glance at the Actions tab now and then.

### Later, when you choose
- **Preregistration #1** (OSF, before 25 Feb 2027): only you can lock it. Ask Claude Code to draft
  the text from `docs/SPEC.md` and the configs.
- **Reading** (optional): the five papers listed in §5 explain the background for interviews.
- **Learning the code**: each module has a study note in `notes/modules/`. Ask Claude Code
  "explain <function>" any time.

> **Local development note.** On this laptop, Windows *Smart App Control* blocks some brand-new
> compiled Python packages, so scikit-learn is pinned to 1.7.2 (works here and on GitHub). The
> local virtual environment lives at `C:\code\venvs\ainv` (outside OneDrive). To run anything
> locally:
> `$env:UV_PROJECT_ENVIRONMENT="C:/code/venvs/ainv"; uv run python -m pytest`

---

## 5. Accounts and links

| What | Link | Why | When |
|---|---|---|---|
| ENTSO-E Transparency Platform | <https://transparency.entsoe.eu/> | All market data (API token) | **Now** |
| ENTSO-E API endpoint | `https://web-api.tp.entsoe.eu/api` | What the code calls | Jan |
| GitHub | <https://github.com> | Code, sealed forecasts, website, automation | Now |
| GitHub fine-grained tokens | <https://github.com/settings/personal-access-tokens> | `DATA_REPO_TOKEN` for the private repo | Jan |
| Claude (paid plan) | <https://claude.ai> | Claude Code | Now |
| Claude Academy | <https://academy.claude.com> | Claude Code 101 course | Now |
| uv | <https://docs.astral.sh/uv/> | Python env & dependency pinning | Now |
| GitHub CLI | <https://cli.github.com/> | Push, PRs from the terminal | Now |
| entsoe-py | <https://github.com/EnergieID/entsoe-py> | Python client for ENTSO-E | Jan |
| OSF | <https://osf.io> | Preregistrations | Feb |
| epftoolbox | <https://github.com/jeslago/epftoolbox> | Reference DM test, LEAR (Lago et al. 2021) | Feb / Jun |
| Chronos (Amazon) | <https://github.com/amazon-science/chronos-forecasting> | Foundation model | Feb |
| TimesFM (Google) | <https://github.com/google-research/timesfm> | Foundation model | Feb |
| EnergyBench | link from the Genov et al. (2026) paper | Live benchmark contribution | Mar |
| neuralforecast | <https://github.com/Nixtla/neuralforecast> | NHITS | Apr |
| PyEPO | <https://github.com/khalil-research/PyEPO> | Optional SPO+ cross-check | Apr |
| Overleaf | <https://www.overleaf.com> | Paper in LaTeX | Jun |
| arXiv | <https://arxiv.org> (endorsement help: <https://info.arxiv.org/help/endorsement.html>) | Preprint; sort out endorsement early | Jun |
| Zenodo (GitHub link) | <https://zenodo.org/account/settings/github/> | Free DOI per release | Jul |
| Docker Desktop | <https://www.docker.com/products/docker-desktop/> | Reproducible image | Jul |
| OpenTimestamps | <https://opentimestamps.org> | Optional extra proof of sealing | Mar |
| Climate Change AI | <https://www.climatechange.ai> | NeurIPS workshop + mentorship | Jun–Aug |
| ACM e-Energy | search "ACM e-Energy 2028 call for papers" | Archival venue | Sep |
| SMARD (Bundesnetzagentur) | <https://www.smard.de> | Background; do **not** reuse its wholesale prices | — |

**Secrets you will hold** (never commit, never paste into chat):
`ENTSOE_API_KEY` (local `.env` + GitHub secret), `DATA_REPO_TOKEN` (GitHub secret only; give it
an expiry and a calendar reminder to renew).

---

## 6. How everything is linked together

```
 Your laptop (this folder)                       GitHub
 ┌─────────────────────────────┐  git push   ┌──────────────────────────────────┐
 │ accuracy-is-not-value/      │ ──────────▶ │ YOU/accuracy-is-not-value (public)│
 │  .env  (token, never pushed)│             │  ├─ Actions: forecast/score/weekly│
 │  pre-push hook blocks main  │             │  │   uses secrets ENTSOE_API_KEY, │
 └─────────────────────────────┘             │  │   DATA_REPO_TOKEN              │
 ┌─────────────────────────────┐             │  ├─ Pages: the live website       │
 │ ainv-data/ (raw snapshots)  │ ──────────▶ │  └─ Releases ──▶ Zenodo DOI       │
 └─────────────────────────────┘             │ YOU/ainv-data (private)  ◀── Actions write snapshots
                                             └──────────────────────────────────┘
 OSF ── preregistration PDFs; their SHA-256 hashes live in prereg/
 EnergyBench ── your fork + pull request adding one model (energybench/)
 arXiv ── preprint, cites the Zenodo DOI and OSF links
```

**How to wire each link (when the plan reaches it):**

1. **Local → public repo:** Step 3 in §4.
2. **Protecting `main`:** the local `tools/hooks/pre-push` hook (built in `scaffold`) stops you
   pushing straight to main; all code goes through pull requests. *Don't* turn on GitHub's
   server-side "require pull request" rule for main unless you let GitHub Actions bypass it —
   otherwise the daily job cannot commit sealed forecasts.
3. **Secrets:** public repo → *Settings → Secrets and variables → Actions → New repository
   secret*: add `ENTSOE_API_KEY` and `DATA_REPO_TOKEN`.
4. **`DATA_REPO_TOKEN`:** GitHub → *Settings → Developer settings → Fine-grained tokens* →
   repository access *Only select repositories → ainv-data* → permission *Contents: Read and
   write* → set an expiry.
5. **GitHub Pages:** public repo → *Settings → Pages → Source: GitHub Actions* (done in March with
   `site-v1`).
6. **Zenodo:** log in to Zenodo with GitHub → *GitHub* settings → switch on
   `accuracy-is-not-value`. Every GitHub release then gets a DOI (July).
7. **OSF:** create a project → *Registrations* → standard preregistration template. After locking,
   commit the PDF and `sha256` hash to `prereg/` (you do this; Claude Code is blocked from
   `prereg/`).
8. **EnergyBench:** fork their repo, add `models/<your_model>/model.yaml`, open a PR saying the
   code was written with Claude Code (March).

---

## 7. Folder map

| Path | What lives there | Who writes it |
|---|---|---|
| `README.md` | Public front page of the repo | Claude Code, you review |
| `CLAUDE.md` | Standing rules Claude Code reads every session | You (Claude Code may propose) |
| `docs/GUIDEBOOK.md` | This manual | Claude Code keeps it current |
| `docs/SPEC.md` | Technical spec Claude Code builds from | You own it |
| `.claude/settings.json` | Plan mode first, Explanatory style, deny rules | You |
| `.claude/skills/` | `/build-module`, `/check-comments`, `/quiz`, `/explain` | You |
| `configs/` | `zones.yaml`, `battery.yaml`, `models.yaml`, `market.yaml` | Locked in prereg |
| `src/ainv/data/` | ENTSO-E client, snapshots, as-of reads, calendar, checks | Claude Code + your `# KG:` |
| `src/ainv/features/` | Feature matrix for one delivery day, as of the cutoff | 〃 |
| `src/ainv/models/` | All 13 models + projection | 〃 |
| `src/ainv/battery/` | LP, MILP fallback, simulator, oracle | 〃 |
| `src/ainv/eval/` | Accuracy, shape, value, DM test, bootstrap, ranking | 〃 |
| `src/ainv/pipeline/` | Daily forecast job, score job, weekly job | 〃 |
| `src/ainv/site/` | Static site builder, templates, JS | 〃 |
| `tools/` | `kg_check.py`, git `hooks/pre-push` | 〃 |
| `tests/` | pytest suite | 〃 |
| `forecasts/YYYY/MM/DD.csv` + `.sha256` | Sealed daily forecasts — **never edited** | GitHub Actions only |
| `schedules/` | Battery schedules from each forecast | GitHub Actions |
| `scores/` | Daily/weekly **aggregated** scores only | GitHub Actions |
| `prereg/` | Preregistration PDFs, hashes, OSF links | You only |
| `notes/log.md` | Weekly lab notebook (3–5 lines/week) | You |
| `notes/modules/` | One study note per module | Claude Code writes, you study |
| `paper/` | LaTeX source | You write the text |
| `energybench/` | Model folder contributed to EnergyBench | Claude Code + you |
| `.github/workflows/` | `tests.yml`, `forecast.yml`, `score.yml`, `weekly.yml` | Claude Code + your `# KG:` |
| `.github/pull_request_template.md` | Study checklist for every merge | You |
| `LICENSE` / `DATA_LICENSE.md` | MIT for code; CC BY 4.0 for your own outputs | — |
| `.env` (not committed) | Your ENTSO-E token | You |

---

## 8. Tools and libraries

*Claude Code adds a row whenever a new dependency arrives. Exact versions are pinned in
`pyproject.toml` and `uv.lock`.*

| Tool | Version | What it does here | Why this one |
|---|---|---|---|
| Python | 3.12 | Language for everything | Mature data/ML ecosystem; runs on Windows and Ubuntu |
| uv | 0.13.13 | Virtual env and exact dependency pinning (`uv.lock`) | Fast; one lock file makes every run reproducible |
| Git + GitHub | — | Version control; the commit history of `forecasts/` is the public proof of sealing | Push times are recorded by GitHub |
| GitHub Actions | — | Runs collect / forecast / score / tests on a schedule | Free for public repos; no server to maintain |
| GitHub Pages | — | Hosts the static website | Free, fast, nothing to crash |
| Claude Code | 2.1.341 | Builds, tests and commits the code; explains it on request | Speed; you decided to let it build everything |
| requests | 2.34.2 | Calls the ENTSO-E REST API | Simple, reliable HTTP |
| pandas | 3.1.2 | Tables and time series | Standard; note pandas 3 semantics (copy-on-write) |
| numpy | 2.5.5 | Arrays and maths | Standard |
| pyarrow | 26.0.1 | Writes/reads Parquet snapshot files | Fast columnar files, small on disk |
| duckdb | 2.0.1 | The as-of SQL query over all snapshots | Reads Parquet directly; supports `QUALIFY` |
| scipy | 1.18.1 | Battery LP (`linprog`, HiGHS) and MILP (`milp`); Spearman/Pearson/Kendall | Free, fast, deterministic solver |
| scikit-learn | 1.7.2 | OLS, HistGradientBoosting, LassoLarsIC (LEAR) | Standard implementations; 1.7.2 because Windows Smart App Control blocks 1.10.0 DLLs on this laptop |
| holidays | 0.111 | German public-holiday flag (fundamentals model) | Small, maintained |
| pyyaml | 6.0.5 | Reads `configs/*.yaml` | Standard |
| python-dotenv | 1.2.4 | Loads `.env` locally (token, data folder) | Keeps secrets out of code |
| jinja2 | 3.1.6 | Renders the website's HTML pages | Simple templates |
| Chart.js | 4.4.1 (CDN) | Draws the charts in the browser | Small, no build step |
| pytest | 9.2.0 | Tests (`python -m pytest`) | Standard |
| ruff | 0.17.7 | Linting | Fast; CI runs it on every push |
| PyTorch (CPU) | 2.9.1 | Trains NHITS and the DFL models; runs the foundation models | Standard; CPU-only build on GitHub (no GPU needed). 2.9.1 because Smart App Control blocks newer DLLs here |
| chronos-forecasting | 2.2.2 | Amazon's Chronos-2 foundation model (with covariates support) | Official package; 2.2.2 because 3.x pulls transformers 5, whose `kernels` DLL is blocked here |
| transformers | 4.57.6 | Used inside Chronos-2 | Pulled in by chronos-forecasting 2.2.2 |
| timesfm | 3.0.2 | Google's TimesFM 2.5 (200M) foundation model | Official package, PyTorch backend |
| Hugging Face Hub | — | Hosts the model weights; we pin exact commits (`configs/models.yaml`) and cache them in CI | The same model bytes every day |

**Why our own ENTSO-E parser instead of entsoe-py.** The XML rules that matter for leakage and
clock changes (curve type A03 compression, resolution per period, several time series per
document, "no data" acknowledgements) are ~100 lines and fully tested in `tests/test_data.py`, so
nothing hidden can change between package versions.

---

## 9. How we build

**Decided 17 Dec 2026:** Claude Code builds, tests and commits the whole project; you push and do
the few things only you can do (secrets, OSF, submissions). The original six-step study loop
(`/build-module` → study → `/check-comments` → `/quiz`) is still available in `.claude/skills/` if
you want to learn a module properly before interviews, but it is no longer required to merge.

How a change gets made:
1. Claude Code works on a branch (`build/...`), writes code + tests + a study note, and runs
   `ruff` and `pytest` until both pass.
2. It merges into `main` locally and updates this guidebook in the same commit.
3. You run `git push`. GitHub runs the tests again on Ubuntu.

**To learn a module later:** open its study note in `notes/modules/`, then ask Claude Code
"explain <function>" or run `/quiz <module>`.

---

## 10. Module register

| Module | Files | Study note | Status |
|---|---|---|---|
| Data pipeline | `data/entsoe_client.py`, `snapshot.py`, `asof.py`, `calendar.py`, `checks.py`, `pipeline/collect.py` | `notes/modules/data-pipeline.md` | ✅ built, 13 tests |
| Automatic collection | `.github/workflows/collect.yml` | `notes/modules/automation.md` | ✅ built (starts after §4) |
| Battery | `battery/lp.py`, `battery/simulate.py` | `notes/modules/battery.md` | ✅ built, 7 tests |
| Wave-1 models | `features/history.py`, `models/base.py`, `naive.py`, `ols.py`, `histgb.py`, `lear.py`, `projection.py`, `registry.py` | `notes/modules/models.md` | ✅ built, 5 tests |
| Metrics + leaderboard | `eval/metrics.py`, `eval/aggregate.py` | `notes/modules/models.md` | ✅ built |
| Daily seal + score | `pipeline/daily.py`, `forecast.yml`, `score.yml` | `notes/modules/automation.md` | ✅ built, 6 tests |
| Retrospective backtest | `pipeline/backtest.py` | `notes/modules/automation.md` | ✅ built |
| Website | `site/build.py`, `templates/`, `static/` | `notes/modules/website.md` | ✅ built |
| Foundation models | `models/foundation.py` | `notes/modules/deep-models.md` | ✅ built, 3 tests |
| Statistics (H1, H2, DM, bootstrap, Holm) | `eval/stats.py` | `notes/modules/statistics.md` | ✅ built, 6 tests |
| Decision-focused (SPO+), NHITS, refit schedule | `models/dfl.py`, `nhits.py`, `registry.py`, `pipeline/tune_dfl.py` | `notes/modules/deep-models.md` | ✅ built, 7 tests |

---

## 11. Glossary

| Term | Meaning |
|---|---|
| **Day-ahead market / SDAC** | Europe's single daily auction where electricity for tomorrow is traded. Bids close at **12:00 Brussels**; prices for each quarter-hour of tomorrow come out early afternoon |
| **Gate** | The 12:00 closing time. Anything made after it is hindsight |
| **Cutoff** | Our own 11:00 limit: only data fetched before it may be used, leaving an hour of safety |
| **Quarter-hour (QH) / MTU** | The 15-minute trading interval. 96 per normal day; 92 or 100 on clock-change days |
| **DE-LU** | The Germany–Luxembourg bidding zone (one price area) |
| **ENTSO-E** | European network of transmission system operators; runs the Transparency Platform we fetch data from |
| **Merit order** | Power plants sorted from cheapest to dearest; the last one needed sets the price |
| **Residual load** | Demand minus wind minus solar — what conventional plants must cover; the strongest single driver of German prices |
| **Negative prices** | When too much inflexible/renewable supply meets low demand, producers pay to deliver |
| **Snapshot / vintage** | A saved copy of data as it looked at the moment we fetched it |
| **As-of query** | "Give me, for each timestamp, the newest value fetched before the cutoff" — prevents leakage |
| **Sealing** | Committing a forecast file plus its SHA-256 hash before the gate, never edited afterwards |
| **SHA-256 hash** | A fingerprint of a file; any change to the file changes the hash |
| **Preregistration** | Publicly locking hypotheses, methods and tests on OSF *before* seeing results |
| **MAE / RMSE / rMAE** | Mean absolute error; root mean squared error; MAE relative to the naive-week model |
| **Spearman / Pearson** | Rank correlation / linear correlation between forecast and actual curves |
| **Cheap-hit / dear-hit rate** | How many of the forecast's 8 cheapest (dearest) QHs are among the actual 8 cheapest (dearest) |
| **LP / MILP** | Linear program / mixed-integer linear program — the battery optimisation |
| **State of charge (SoC)** | Energy in the battery (MWh) |
| **Round-trip efficiency** | Share of energy you get back after charging then discharging (0.85) |
| **Oracle profit** | What the battery would earn with perfect knowledge of prices |
| **Realised profit** | What the schedule from a forecast earns at the real prices |
| **Regret** | Oracle − realised. Lower is better |
| **Capture** | Total realised ÷ total oracle over a window |
| **EW3** | Equal-weight average of OLS, HistGB and LEAR forecasts |
| **LEAR** | LASSO-estimated autoregressive model; one LASSO per quarter-hour |
| **Foundation model** | Large pre-trained time-series model used zero-shot (Chronos-2, TimesFM) |
| **Decision-focused learning (DFL)** | Training a model to make good decisions (profit) rather than small errors |
| **SPO+** | A convex loss for decision regret that can be trained with gradients (Elmachtoub & Grigas, 2022) |
| **Anchoring** | Forcing a forecast's daily mean to a trusted level (OLS), so DFL only changes the day's shape |
| **Projection** | Clipping forecasts to the market price floor and cap |
| **Kendall's τ** | Agreement between two rankings: 1 = identical, 0 = unrelated. τ = 0.6 ≈ 80% of pairs ordered the same way |
| **Diebold–Mariano (DM) test** | Tests whether one model's losses are reliably lower than another's |
| **HAC / Newey–West** | Variance estimate that allows for autocorrelated daily losses |
| **Block bootstrap** | Resampling whole 7-day blocks to get confidence intervals while keeping weather-spell correlation |
| **Holm correction** | Adjusting p-values when making many comparisons at once |
| **`# KG:` comment** | Your own explanation of a block of code, required before merge |

---

## 12. Change log

*One dated line per change: what and why. Newest first.*

- **2026-12-21** — Fixed `.gitignore`: the rule `data/` (meant for raw data) also hid the code
  folder `src/ainv/data/`, so it was never committed and the first `tests` run on GitHub failed.
  The raw-data rules now match only top-level folders (`/data/`, `/raw/`, `/ainv-data/`).
- **2026-12-18** — Backtest of all 13 models over 350 days (no model errors); results table in §3
  rewritten. DFL λ = 0.1 and learning rate 1e-3 chosen on validation. H2 and H3 hold in both
  windows; H1 not met; best model Chronos-2 with covariates.
- **2026-12-18** — Added the remaining six models. Foundation models Chronos-2, Chronos-2 with
  load/wind/solar covariates and TimesFM 2.5, run zero-shot on 28 days of prices with weights pinned
  to exact Hugging Face commits. Decision-focused DFL-V3 (linear) and DFL-V4 (32-unit network)
  trained with anchored SPO+ (loss, gradient and anchoring tested); NHITS written in PyTorch
  because neuralforecast needs Ray. NHITS and DFL refit every 28 days; λ and learning rate chosen
  on the validation window only (`tune_dfl`). Workflows now cache packages and model weights; the
  forecast job may run 45 minutes. The website shows the H1/H2/H3 verdicts. torch 2.9.1,
  chronos-forecasting 2.2.2 and transformers 4.57.6 pinned because Smart App Control blocks newer
  versions on this laptop.

- **2026-12-17** — Backfill complete (443 days, 1 Oct 2025 – 17 Dec 2026, all five series; only issue:
  wind/solar on 26 Oct 2025 lack the repeated hour). Full retrospective backtest run (350 days, no
  model errors); results added to §3. Real-data dry run of the morning job sealed 18 Dec with 6
  models (fundamentals skipped: tomorrow's forecasts not yet published at 04:20 UTC). Fixed:
  Windows line endings in seal files; large ENTSO-E wind/solar requests now split into weeks.
  Website checked in the browser; rank-axis ticks and colours tidied.

- **2026-12-17** — Statistics module: Diebold–Mariano with Newey–West variance (7 lags), circular
  7-day block bootstrap (4,000 draws), H1 τ test with interval, H2 within-day correlation test,
  Holm correction. Backfill made resumable (≤20 min per CI run) because ENTSO-E answered slowly.

- **2026-12-17** — **Change of plan (your decision): Claude Code builds and commits the whole
  project; data collects automatically; no emails to anyone.** Built and committed: data pipeline
  (own ENTSO-E parser, Parquet snapshots, DuckDB as-of reads, 96-slot calendar, quality checks),
  collector with one-off backfill, battery LP + MILP fallback, wave-1 models (naive ×2, OLS, HistGB,
  LEAR, EW3, HistGB-fundamentals), metrics and leaderboard, daily seal/score jobs, retrospective
  backtest, static website, and workflows `collect`, `forecast`, `score`, `tests`. SDAC limits set
  to −600/+4000 €/MWh; EUR/INR rate provisional (98.5785, ECB 16 Dec 2026). scikit-learn pinned to
  1.7.2 because Windows Smart App Control blocks 1.10.0. Days sealed before 1 Mar 2027 are labelled
  *pilot*. Real-data check: 25 Oct 2026 (autumn clock change) returned 100 quarter-hours in all series.

- **2026-12-10** — ENTSO-E API-access email sent. Installed uv 0.13.13 (Python envs), GitHub CLI
  2.106.1 (repos/PRs from the terminal) and Claude Code CLI 2.1.341. Next: `gh auth login`.
- **2026-12-10** — ENTSO-E granted RESTful API access. Next: generate the token, save it in
  `.env`, and check it with a one-off request for the DE-LU load forecast (free-to-reuse data,
  so no prices are touched).
- **2026-12-10** — Token saved in `.env` and tested: DE-LU load forecast for 9 Dec 2026 came
  back HTTP 200, PT15M, 96 points. ENTSO-E access is fully working.
- **2026-12-17** — GitHub repos created (public `accuracy-is-not-value`, private `ainv-data`).
  Git identity set to the GitHub noreply email; `origin` linked; first commit of the set-up files
  made on `main` (not yet pushed).
- **2026-12-17** — GitHub CLI logged in. Private repo `ainv-data` cloned to `C:\code\ainv-data`,
  outside OneDrive, because it will hold many Parquet snapshot files.
- **2026-12-09** — ENTSO-E account registered. Next: API-access email, then token into `.env`.
- **2026-12-09** — Project created in `Documents/accuracy-is-not-value`: folder skeleton,
  `CLAUDE.md`, `.claude/settings.json`, four skills (build-module, check-comments, quiz, explain),
  `docs/SPEC.md`, this guidebook, configs (zones, battery, models, market — price limits and EUR
  conversion left as TODO to look up), PR template, licences, `.gitignore`, `.env.example`,
  `notes/log.md`. Git initialised locally.
