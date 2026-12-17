# Study note — Data pipeline

Files: `src/ainv/data/{entsoe_client,snapshot,asof,calendar,checks}.py`, `src/ainv/pipeline/collect.py`
Tests: `tests/test_data.py`, `tests/test_calendar.py`, `tests/test_collect.py`

## Purpose
Get every input from ENTSO-E, keep a timestamped copy of each version ("snapshot"), and let a
forecast read only what was known before 11:00 Brussels on the issue day. This is what makes the
live test free of hindsight.

## Inputs and outputs
| Step | In | Out |
|---|---|---|
| `fetch_group(group, zone, start, end)` | tz-aware UTC bounds | long frame `series, zone, ts_utc (UTC), value, unit, resolution` |
| `write_snapshots(df, data_dir, fetched_at, vintage)` | that frame | one Parquet per series/zone/delivery day: `raw/{series}/{zone}/delivery=YYYY-MM-DD/fetched=YYYYMMDDTHHMMSSZ.parquet` |
| `read_asof(data_dir, series, zone, cutoff)` | cutoff (UTC) | `ts_utc, value`, newest version fetched before the cutoff |
| `series_to_slot_matrix(ts, values)` | long series | (delivery day × 96 slots) matrix |

Series: `price` (€/MWh), `load_fc`, `solar_fc`, `wind_on_fc`, `wind_off_fc` (MW).

## Walkthrough
1. **Fetch.** `entsoe_client` builds the query (document type, process type, zone EIC, UTC period),
   spaces calls ≥ 0.5 s apart, retries only network/5xx errors slowly, and never retries a 429.
2. **Parse.** For each `TimeSeries → Period`: start, end, resolution (PT15M…), and points
   (position, value). With curve type **A03**, a missing position means "same as the previous
   value", so it is filled forward; with A01 a missing position is a real gap.
3. **Select.** If both 15- and 60-minute series exist, keep the 15-minute one; one value per timestamp.
4. **Snapshot.** Split by delivery day (Europe/Berlin), compare with the newest existing snapshot,
   and write a new file only if values changed. So the first file's name is the **arrival time**.
5. **As-of read.** DuckDB reads all files of a series and keeps, for each `ts_utc`, the row with the
   latest `fetched_at_utc` that is still before the cutoff (`QUALIFY row_number() … = 1`).
6. **Checks.** Points per day (92/96/100), duplicates, gaps, PT15M, price limits → `logs/data_issues.csv`.

## Key decisions
- **UTC everywhere; Berlin only for "which day".** A winter delivery day = 23:00 UTC → 23:00 UTC.
- **96-slot days.** Models see a day as 96 local quarter-hour slots. The autumn day (100 QH) averages
  the repeated hour; the spring day (92 QH) has 4 empty slots, filled by interpolation for lags.
- **Backfill vintage.** History downloaded today is labelled `historical_latest`; it may contain
  revisions made after the gate, so retrospective results are flagged as secondary.
- **Resumable backfill.** ENTSO-E can be slow (≈10 min per month); finished months are recorded in
  `logs/backfill_progress.json` and each CI run spends at most 20 minutes.

## Worked example — the as-of rule
Snapshots of the D+1 load forecast fetched at 08:00, 09:59:59 and 10:00:01 UTC on a winter day D
(cutoff 11:00 Brussels = 10:00 UTC). `read_asof(cutoff=10:00 UTC)` returns the 09:59:59 version;
the 10:00:01 version is invisible. `test_cutoff` checks exactly this.

## Edge cases
Clock-change days (92/100), ENTSO-E "No matching data" acknowledgements (→ empty, not error),
A03 compression, a 200 OK with an incomplete day (caught by the point count), HTTP 429.

## Tests → bugs they catch
| Test | Bug caught |
|---|---|
| `test_cutoff` | a forecast reading data fetched after 11:00 |
| `test_historical_vintage_only_when_allowed` | backfilled data leaking into a strict live read |
| `test_points_per_day`, `test_clock_change_slots_roundtrip` | wrong day boundaries on clock-change days |
| `test_parse_a03_fills_forward` | silently dropping compressed points |
| `test_snapshot_skips_unchanged` | thousands of duplicate files |
| `test_backfill_resumes` | refetching history every run / never finishing |
