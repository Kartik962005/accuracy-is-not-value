# Accuracy Is Not Value – Live

Every morning before the 12:00 auction, this project forecasts Germany's 96 quarter-hour
day-ahead electricity prices for tomorrow with up to 13 models, simulates a battery trading on
each forecast, and ranks the models twice: **by accuracy and by money**.

- Live site: *coming 1 March 2027* (GitHub Pages)
- Preregistration #1 (OSF): *by 25 Feb 2027*
- Preregistration #2 (OSF): *by 25 Apr 2027*

**Research question.** In Europe's 15-minute day-ahead market, does ranking forecasts by accuracy
pick the same models as ranking them by battery value? And does a decision-focused model beat a
simple average of statistical forecasts?

## Rules this project keeps
- Forecasts are sealed with a SHA-256 hash and committed before the 12:00 gate; sealed files are
  never edited and missed days are never backfilled.
- Only data fetched before 11:00 Brussels time is used.
- Raw prices are never republished; only our own forecasts, schedules and aggregated scores.

## Repository guide
- `docs/GUIDEBOOK.md` — plain-English manual: what this is, how it is built, status
- `docs/SPEC.md` — technical specification
- `notes/log.md` — weekly lab notebook

## Reproduce
*Instructions arrive with the `scaffold` module.*

## AI use
The code is written with Claude Code from my specification; I review, comment, test and
document every module before it is merged.

Data source: ENTSO-E Transparency Platform. Code: MIT. Own forecasts and scores: CC BY 4.0.
