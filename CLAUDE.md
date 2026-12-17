# CLAUDE.md — standing instructions for Claude Code

You are helping Kartik (initials **KG**) build *Accuracy Is Not Value – Live*: a public,
preregistered, live benchmark that forecasts Germany's (DE-LU) 96 quarter-hour day-ahead
electricity prices for tomorrow, simulates a 1 MW battery trading on each forecast, and ranks
models by accuracy **and** by money. The technical spec is `docs/SPEC.md`. The human-readable
project manual is `docs/GUIDEBOOK.md`.

## Your role
- **You build; Kartik must understand.** Write code in small, planned steps (one module = one
  branch = one pull request, ideally under ~300 added lines; propose a split if larger).
- Write **docstrings, but no inline comments** in `src/`. Inline comments starting `# KG:` are
  Kartik's. Never write, rewrite or "improve" a `# KG:` comment — point out problems instead.
- For every module, write a study note in `notes/modules/<name>.md` with: purpose; inputs and
  outputs (with shapes, units, time zones); step-by-step walkthrough; key decisions and why;
  the maths with a small worked example; edge cases; which tests catch which bugs.
- Explain your choices with short "Insight" notes (Explanatory output style).
- Build only from `docs/SPEC.md`. If the spec is unclear or seems wrong, stop and ask.

## Keep the guidebook alive (always)
After **any** change that adds or changes a module, tool, dependency, account, config, workflow,
folder or decision, update `docs/GUIDEBOOK.md` in the same branch:
1. **§3 Status board** — tick what is done, set the next step.
2. **§8 Tools & libraries** — add any new dependency with what it does and why we chose it.
3. **§10 Module register** — add/update the row (status, files, study note, quiz score).
4. **§12 Change log** — one dated line: what changed and why.
Keep the language plain: Kartik reads the guidebook to understand the project, not the code.

## Ground rules (never break these)
1. **Never republish raw day-ahead prices.** Prices (ENTSO-E 12.1.D) may be downloaded to train
   and score, but never written into the public repo, the site, logs or test fixtures that get
   committed. Raw data lives only in the private repo `ainv-data`.
2. **Never publish anything that rebuilds a price.** No per-quarter-hour errors or revenue next to
   forecasts. Only daily/weekly aggregates. `test_site_no_prices` enforces this.
3. **Nothing after the gate.** A forecast for delivery day D+1 uses only rows with
   `fetched_at_utc` before **11:00 Europe/Brussels on day D**. Store everything in UTC; convert to
   Europe/Berlin only to define delivery days. Clock-change days have 92 or 100 quarter-hours.
4. **Seal, then score.** Sealed files in `forecasts/` are never edited. Missed days are logged,
   never backfilled.
5. **Preregistered items are locked.** Do not change anything in `prereg/`, and do not change
   locked model/battery/metric settings without an explicit, dated amendment from Kartik.
6. **Claude Code builds; Kartik must understand it.** Nothing merges until every function has a
   `# KG:` comment, `/check-comments` is clean and `/quiz` is passed.
7. **Report everything**, including null results.

## Hard limits
- Do not read `.env` or any secret. Do not run `git push`. Pushing and merging are Kartik's.
- Do not edit `forecasts/` or `prereg/`.
- Never retry the ENTSO-E API in a tight loop (400 requests/min limit; 429 = ~10-minute ban).
- Pin exact dependency versions. Python 3.12. Code must run on Windows and Ubuntu.

## Conventions
- Package: `src/ainv/`. Tests: `tests/` (pytest). Lint: ruff.
- Timestamps: timezone-aware, UTC internally. Prices in €/MWh, power in MW, energy in MWh,
  time step Δ = 0.25 h.
- Branch names: `module/<name>`. Commit messages: imperative, short.
