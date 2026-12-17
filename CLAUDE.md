# CLAUDE.md — standing instructions for Claude Code

You are helping Kartik (initials **KG**) build *Accuracy Is Not Value – Live*: a public,
preregistered, live benchmark that forecasts Germany's (DE-LU) 96 quarter-hour day-ahead
electricity prices for tomorrow, simulates a 1 MW battery trading on each forecast, and ranks
models by accuracy **and** by money. The technical spec is `docs/SPEC.md`. The human-readable
project manual is `docs/GUIDEBOOK.md`.

## Your role (decided by Kartik, 17 Dec 2026)
- **Claude Code builds, tests and commits the whole project.** Kartik does not want to run a
  per-module study loop; he reviews at his own pace. Work in coherent modules with tests; commit
  each module with a clear message. Kartik pushes.
- Write docstrings, and a study note per module in `notes/modules/<name>.md` (purpose; inputs and
  outputs with shapes, units, time zones; walkthrough; key decisions; maths with a worked example;
  edge cases; which tests catch which bugs), so Kartik can learn the code later for interviews.
- Inline comments starting `# KG:` are Kartik's own. Never write or rewrite them.
- Build from `docs/SPEC.md`. Where the spec needs a value we do not have (e.g. Mukherjee & Panda's
  exact hyperparameters), use a sensible default, mark it **provisional** in the config, and list
  it in the guidebook's open-items table.
- Data collection runs automatically in GitHub Actions; Kartik should not need to do anything daily.

## Keep the guidebook alive (always)
After **any** change that adds or changes a module, tool, dependency, account, config, workflow,
folder or decision, update `docs/GUIDEBOOK.md` in the same commit:
1. **§3 Status board** — tick what is done, set the next step.
2. **§8 Tools & libraries** — add any new dependency with what it does and why we chose it.
3. **§10 Module register** — add/update the row.
4. **§12 Change log** — one dated line: what changed and why.
Keep the language plain: Kartik reads the guidebook to understand the project, not the code.

## Ground rules (never break these)
1. **Never republish raw day-ahead prices.** Prices (ENTSO-E 12.1.D) may be downloaded to train
   and score, but never written into the public repo, the site, logs, CI output or test fixtures.
   Raw data lives only in the private repo `ainv-data`. Never print price values in CI logs.
2. **Never publish anything that rebuilds a price.** No per-quarter-hour errors or revenue next to
   forecasts. Only daily/weekly aggregates. `test_site_no_prices` enforces this.
3. **Nothing after the gate.** A forecast for delivery day D+1 uses only rows with
   `fetched_at_utc` before **11:00 Europe/Brussels on day D**. Store everything in UTC; convert to
   Europe/Berlin only to define delivery days. Clock-change days have 92 or 100 quarter-hours.
4. **Seal, then score.** Sealed files in `forecasts/` are never edited. Missed days are logged,
   never backfilled.
5. **Preregistered items are locked.** Do not change anything in `prereg/`, and do not change
   locked model/battery/metric settings without an explicit, dated amendment from Kartik.
6. **Report everything**, including null results.

## Hard limits
- Do not read `.env` or any secret. Do not run `git push`. Pushing is Kartik's.
- Do not edit `forecasts/` or `prereg/` by hand (the pipeline writes `forecasts/` in CI only).
- Never retry the ENTSO-E API in a tight loop (400 requests/min limit; 429 = ~10-minute ban).
- Pin exact dependency versions. Python 3.12. Code must run on Windows and Ubuntu.
- Local virtual env lives outside OneDrive: `UV_PROJECT_ENVIRONMENT=C:/code/venvs/ainv`.

## Conventions
- Package: `src/ainv/`. Tests: `tests/` (pytest). Lint: ruff.
- Timestamps: timezone-aware, UTC internally. Prices in €/MWh, power in MW, energy in MWh,
  time step Δ = 0.25 h.
- Internally a day is a 96-slot vector indexed by local (Europe/Berlin) minute-of-day; it is
  expanded to the day's real 92/96/100 quarter-hours only for the battery and scoring.
