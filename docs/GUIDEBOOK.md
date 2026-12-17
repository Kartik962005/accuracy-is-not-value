# Guidebook — Accuracy Is Not Value – Live

> **What this file is.** The plain-English manual for the whole project: what it is, how it
> works, what to do next, which accounts and links you need, what every folder and tool is for,
> and what has been built so far. It is a **living document**: Claude Code updates §3, §8, §10
> and §12 in every module branch (this rule is in `CLAUDE.md`). If something here is out of date,
> say "update the guidebook".
>
> Last updated: 17 Dec 2026

**Contents**
1. [What this project is](#1-what-this-project-is)
2. [How it works: one day in the life](#2-how-it-works-one-day-in-the-life)
3. [Status board](#3-status-board)
4. [What to do now (step by step)](#4-what-to-do-now-step-by-step)
5. [Accounts and links](#5-accounts-and-links)
6. [How everything is linked together](#6-how-everything-is-linked-together)
7. [Folder map](#7-folder-map)
8. [Tools and libraries](#8-tools-and-libraries)
9. [How we build: the six-step loop](#9-how-we-build-the-six-step-loop)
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

*Claude Code updates this after every module.*

**Phase:** December 2026 — set-up
**Next step:** push the first commit, set `AINV_DATA_DIR` in `.env`, then run `/build-module scaffold`.

| Area | Status |
|---|---|
| Project folder, guidebook, spec, Claude Code settings & skills | ✅ done (9 Dec 2026) |
| Git repository initialised locally | ✅ done — first commit `ec2fc14` (17 Dec 2026) |
| ENTSO-E account | ✅ registered (9 Dec 2026) |
| ENTSO-E API access | ✅ granted (10 Dec 2026) |
| ENTSO-E token generated and saved in `.env` | ✅ done and tested (10 Dec 2026) — HTTP 200, PT15M, 96 points |
| uv, GitHub CLI, Claude Code CLI installed | ✅ done (10 Dec 2026) — uv 0.13.13, gh 2.106.1, Claude Code 2.1.341 (plus Python 3.12.10, Git 2.55, VS Code) |
| GitHub repos | ✅ created (17 Dec 2026): [Kartik962005/accuracy-is-not-value](https://github.com/Kartik962005/accuracy-is-not-value) (public), [Kartik962005/ainv-data](https://github.com/Kartik962005/ainv-data) (private) |
| Git name + email set | ✅ "Kartik Gupta", GitHub noreply address (keeps your Gmail out of public commits) |
| Local folder linked to public repo (`origin`) | ✅ done; first commit made locally |
| GitHub CLI login (`gh auth login`) | ✅ logged in as Kartik962005 (17 Dec 2026) |
| First push to GitHub | ⬜ to do (you) — `git push -u origin main` |
| Private repo cloned to `C:\code\ainv-data` | ✅ done (17 Dec 2026) — empty until January's data modules |
| `AINV_DATA_DIR=C:\code\ainv-data` set in `.env` | ⬜ to do (you) |
| Practice module `scaffold` | ⬜ not started |
| Reading notes (5 papers) | ⬜ to do |
| Email Dr. Panda for replication package | ⬜ to do |
| Supervisors agreed (Dr. Kalla, Dr. Yadav) | ⬜ to do |
| SDAC price limits looked up → `configs/market.yaml` | ⬜ to do |

---

## 4. What to do now (step by step)

Work top to bottom. Tick boxes here or in §3 as you go.

### Step 1 — ENTSO-E API access (do this first: it takes up to 3 working days)
- [x] Register at <https://transparency.entsoe.eu/> (top-right: Login → Register). *Done 9 Dec 2026.*
- [x] Email **transparency@entsoe.eu**, subject **"RESTful API access"**, body: the email address
      you registered with. *Sent 10 Dec 2026.*
- [ ] When access arrives: log in → **My Account Settings** → **Generate a new token**.
- [ ] Copy `.env.example` to `.env` in the project folder and paste the token after
      `ENTSOE_API_KEY=`. `.env` is gitignored and Claude Code is blocked from reading it.

### Step 2 — Install the missing tools
✅ *Done 10 Dec 2026: uv 0.13.13, GitHub CLI 2.106.1 and Claude Code 2.1.341 installed into
`C:\Users\karti\.local\bin` and `C:\Program Files\GitHub CLI`. Open a new terminal for them to be
found.* For reference, the commands were:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```
```powershell
winget install --id GitHub.cli
```
```powershell
irm https://claude.ai/install.ps1 | iex
```
Then open a **new** terminal and check:
```powershell
uv --version; gh --version; claude --version
```
Log in: run `gh auth login` (choose GitHub.com → HTTPS → browser) and `claude` (log in with your
paid Claude plan).

Git does not know who you are yet — set your name and email once (use the email of your GitHub
account, or GitHub's private `noreply` address from *Settings → Emails*):
```powershell
git config --global user.name "Your Name"
```
```powershell
git config --global user.email "you@example.com"
```

> **OneDrive note.** This folder is inside OneDrive (`Documents` is synced). Git repos and Python
> virtual environments in OneDrive can be slow or hit "file in use" errors. If that happens, either
> right-click the folder → *Always keep on this device*, or move the project to `C:\code\`.
> Keep the private data repo **outside** OneDrive if you can (e.g. `C:\code\ainv-data`), since it
> will hold many Parquet files.

### Step 3 — Create the two GitHub repos
- [x] Public: <https://github.com/new> → name **`accuracy-is-not-value`**, Public,
      **do not** add a README/licence (they already exist here).
- [x] Private: <https://github.com/new> → name **`ainv-data`**, Private, add a README.
- [ ] Link this folder to the public repo (replace `YOUR-USER`):
```powershell
git remote add origin https://github.com/Kartik962005/accuracy-is-not-value.git
```
```powershell
git push -u origin main
```
- [ ] Clone the private repo next to it, outside OneDrive if possible:
```powershell
git clone https://github.com/Kartik962005/ainv-data.git C:\code\ainv-data
```
  …and set `AINV_DATA_DIR=C:\code\ainv-data` in `.env`.

### Step 4 — Learn the tool (about 1–2 hours)
- [ ] Free **Claude Code 101** course at <https://academy.claude.com>.
- [ ] Open the project in VS Code (`code .` in the folder) and run `claude` in VS Code's terminal,
      so the code sits next to the conversation. You can also keep using the Claude desktop app's
      Code tab on this folder — the skills and settings work in both.

### Step 5 — Practice module: `scaffold`
- [ ] Start Claude Code in this folder (it opens in plan mode) and type `/build-module scaffold`.
- [ ] It builds: `pyproject.toml`, `.github/workflows/tests.yml`, `tools/kg_check.py`,
      `tools/hooks/pre-push`, and a small script that fetches one day of DE-LU prices and checks
      there are 96 values.
- [ ] Run the full loop (§9) once, quiz included.

### Step 6 — Reading (one page of your own notes each, in `notes/reading/`)
- [ ] Mukherjee & Panda (2026) — forecast projection and decision regret, battery arbitrage
- [ ] Genov, Martinez Alonso & Bergmeir (2026) — EnergyBench
- [ ] Maciejowska, Lipiecki & Uniejewski — statistical and economic evaluation of forecasts
- [ ] Hirsch & Ziel (2026) — probabilistic forecasts and battery trading
- [ ] Lipiecki & Weron (2026) — foundation models for price forecasting and battery arbitrage
- [ ] Market basics: day-ahead auction, merit order, negative prices, the switch to 15 minutes

### Step 7 — People
- [ ] Email Dr. Akash Ashirbad Panda (IIT Indore): you are preregistering a live European
      replication; ask for the replication package.
- [ ] Send Dr. Kalla (main supervisor) and Dr. Yadav (co-supervisor, deep learning) a one-page
      proposal. Say plainly that Claude Code writes the code and show them the study loop (§9).
      Agree a meeting every two weeks.

### Step 8 — Small data jobs
- [ ] Look up the current SDAC harmonised price floor and cap from an official source and fill in
      `configs/market.yaml` (with source URL and date).

**December is done when:** the token works, `scaffold` has passed the whole loop, and your
supervisors have agreed the plan.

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

*Claude Code adds a row whenever a new dependency arrives.*

| Tool | What it does here | Why this one | Added |
|---|---|---|---|
| Python 3.12 | Language for everything | Mature data/ML ecosystem; runs on Windows and Ubuntu | Dec 2026 |
| Git + GitHub | Version control; sealed-forecast history is the proof of no hindsight | Push timestamps are public evidence | Dec 2026 |
| Claude Code | Writes code from the spec; explains, checks comments, quizzes | Speed, with the study loop keeping you the expert | Dec 2026 |
| VS Code | Editor, with Claude Code in its terminal | Code and conversation side by side | Dec 2026 |
| *planned:* uv | Virtual env and pinned dependencies | Fast; one lock file for exact reproducibility | Dec (scaffold) |
| *planned:* pytest, ruff | Tests and linting | Standard; CI runs both on every push | Dec (scaffold) |
| *planned:* entsoe-py, pandas, pyarrow, duckdb | Fetching, Parquet snapshots, as-of SQL queries | DuckDB reads Parquet directly and supports `QUALIFY` | Jan |
| *planned:* holidays | German public-holiday flag | Small, reliable | Jan |
| *planned:* scikit-learn | OLS, HistGradientBoosting, LassoLarsIC (LEAR) | Matches Mukherjee & Panda's setup | Feb |
| *planned:* scipy | Battery LP (`linprog`, HiGHS) and MILP fallback (`milp`) | Free, fast, deterministic | Feb |
| *planned:* PyTorch (CPU) | Decision-focused models; needed by foundation models | Autograd handles anchoring/clipping gradients | Feb |
| *planned:* Chronos-2, TimesFM 2.5 | Zero-shot foundation models | H4; pinned versions and revisions | Feb |
| *planned:* sktime | Wrap one model for EnergyBench | EnergyBench expects an sktime forecaster | Mar |
| *planned:* jinja2 + Chart.js | Static website | No server to crash; fast on phones | Mar |
| *planned:* neuralforecast | NHITS | Standard implementation | Apr |
| *planned:* Docker | One reproducible image | Reviewers can rerun everything | Jul |

---

## 9. How we build: the six-step loop

One module = one branch = one pull request. Nothing reaches `main` until your own comments are in
the code and you have passed the quiz.

| # | Step | Who leads | What you type / do |
|---|---|---|---|
| 1 | **Plan** | Claude Code | Start `claude` (opens in plan mode) → `/build-module <name>` → read the plan, ask questions, approve |
| 2 | **Build** | Claude Code | It makes branch `module/<name>`, code, tests, study note `notes/modules/<name>.md`, updates this guidebook |
| 3 | **Study** | You | Read the note, then the code top to bottom. Run it on one real day, print each step. Add `# KG:` comments above every function and non-obvious block. Stuck? `/explain <function>` |
| 4 | **Check** | Claude Code | `/check-comments <file>` → each comment marked correct / vague / wrong / missing. It never rewrites them; you fix them |
| 5 | **Prove** | You | `/quiz <name>` → 5 questions, one at a time. Two misses → back to step 3. Pass → it sets one small change for you to code yourself |
| 6 | **Merge** | You | Push the branch, open a PR (template asks for quiz score + your change), wait for green CI, merge. Add 3–5 lines to `notes/log.md` |

**Rules of thumb**
- Keep modules under ~300 added lines; ask Claude Code to split bigger ones.
- For maths-heavy modules (battery LP, SPO+, statistics) work the equations on paper first.
- Commit before anything risky. `/rewind` (or Esc twice) undoes Claude Code's edits in a session;
  git is the real safety net.
- `/clear` between modules. `claude -c` continues the last session; `claude -r` picks an older one.
- Check `/usage` weekly so a deadline week doesn't stall on limits.
- The settings block Claude Code from reading `.env`, editing `forecasts/` or `prereg/`, and
  running `git push`.

---

## 10. Module register

*Claude Code adds/updates a row when it builds a module; you fill in the quiz score after step 5.*

Status values: ⬜ not started · 🔨 built – awaiting study · 📖 studying · ✅ merged

| Module | Month | Files | Study note | Status | Quiz | Your change |
|---|---|---|---|---|---|---|
| scaffold | Dec | pyproject.toml, tests.yml, kg_check.py, pre-push, fetch-one-day script | — | ⬜ | — | — |
| entsoe-client | Jan | src/ainv/data/entsoe_client.py | — | ⬜ | — | — |
| snapshot-asof | Jan | data/snapshot.py, data/asof.py | — | ⬜ | — | — |
| calendar-checks | Jan | data/calendar.py, data/checks.py | — | ⬜ | — | — |
| naive | Jan | models/naive.py | — | ⬜ | — | — |
| battery-lp | Feb | battery/lp.py, simulate.py, oracle.py | — | ⬜ | — | — |
| stat-models | Feb | models/ols.py, histgb.py, lear.py, ensemble.py, projection.py | — | ⬜ | — | — |
| fundamentals | Feb | features/build.py, models/histgb (fund.) | — | ⬜ | — | — |
| foundation-models | Feb | models/chronos2.py, timesfm25.py | — | ⬜ | — | — |
| score-job | Mar | pipeline/score_job.py, eval/accuracy.py, value.py | — | ⬜ | — | — |
| site-v1 | Mar | site/build.py, templates | — | ⬜ | — | — |
| spo-plus | Apr | models/dfl_spo.py | — | ⬜ | — | — |
| dfl-train | Apr | DFL-V3/V4 training | — | ⬜ | — | — |
| nhits | Apr | models/nhits.py | — | ⬜ | — | — |
| shape-metrics | Apr | eval/shape.py, rank-flip + replay pages | — | ⬜ | — | — |
| stats | Jun | eval/dm.py, bootstrap.py, ranking.py | — | ⬜ | — | — |
| docker-reproduce | Jul | Dockerfile, reproduce script | — | ⬜ | — | — |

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
