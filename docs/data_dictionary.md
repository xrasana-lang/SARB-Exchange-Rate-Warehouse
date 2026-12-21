# Data Dictionary

This document describes each SARB series loaded into the warehouse, its
semantics, and how it is represented in the mart. It is the reference for
questions like "is cpi_yoy an index or a percentage?".

## Source

All series are loaded from the SARB Web API (`custom.resbank.co.za/SarbWebApi`).
Each raw response is stored in object storage before any database write, then
parsed into `raw.sarb_observations` (append-only JSONB). The warehouse layers
type and validate that raw data.

The raw table stores the full JSONB response in `payload` and has no date
column; the period is extracted by the staging view (`stg_sarb_observations`),
not stored in raw. Raw rows are deduplicated on `(series_code, md5(payload))`,
so a revised value for the same period is stored as a second row rather than
overwriting the first.

## Series

### EXCX135D — USD/ZAR exchange rate

| Field | Value |
|---|---|
| Indicator | USD/ZAR exchange rate |
| Unit | Rand per 1 US Dollar |
| Frequency | Daily (weekdays) |
| Period meaning | The trading date the rate refers to |
| Expected missing | Weekdays that are South African public holidays (see `sa_public_holidays` seed) |
| Revision behaviour | Raw is append-only; `fct_observations` keeps the current value per (series, period) |
| Value kind | Rate |
| Mart column | `usd_zar`, keyed on `observation_date` |

### MMRD000A — Prime lending rate

| Field | Value |
|---|---|
| Indicator | Prime lending rate |
| Unit | Percent per annum |
| Frequency | Daily (weekdays) |
| Period meaning | The date the rate applies to; a step series that changes only when the rate changes |
| Expected missing | SA public holidays, plus three known source gaps (below) |
| Revision behaviour | Raw is append-only; `fct_observations` keeps the current value per (series, period) |
| Value kind | Rate (percent) |
| Mart column | `prime_rate`, keyed on `observation_date` |

Known source gaps (no observation returned by the SARB API, checked directly
2026-12-18, cause not confirmed) — see `known_gaps` seed:

- 2022-11-01
- 2025-11-06
- 2025-11-07

**Open item:** 76 prime rows dated on Saturdays (2020-01-04 to 2025-08-02) are
unexplained and untested.

### CPI1000F — Consumer price inflation, year on year

| Field | Value |
|---|---|
| Indicator | Consumer price index (the indicator name) |
| Unit | **Percent year-on-year** (12-term percentage change) — **not an index** |
| Frequency | Monthly |
| Period meaning | Month-end; one value per month |
| Expected missing | None known; the series starts where the API history starts |
| Revision behaviour | Raw is append-only; `fct_observations` keeps the current value per (series, period) |
| Value kind | Percentage (year-over-year inflation) |
| Mart column | `cpi_yoy` (value) and `cpi_period` (the month-end it belongs to) |

> **Naming note:** the indicator is *called* "Consumer price index", but the
> value returned by the API for CPI1000F is a **year-over-year percentage**
> (e.g. 5.2 means 5.2% inflation), not an index level (e.g. 108.9). The mart
> column is therefore named `cpi_yoy`, and a dbt test guards it to a plausible
> range (-5 to 25) so an index value would be caught.

## Mart: `mart_daily_indicators`

One row per date that has a USD/ZAR or prime rate value. Missing daily values
stay null (no forward fill for daily series). CPI is carried forward — see the
caveat below.

| Column | Type | Meaning |
|---|---|---|
| `observation_date` | date | The date of the daily observations; unique |
| `usd_zar` | numeric | USD/ZAR rate for that date (EXCX135D); null if the series has no value that day |
| `prime_rate` | numeric | Prime lending rate for that date (MMRD000A); null if the series has no value that day |
| `cpi_yoy` | numeric | Year-over-year CPI inflation in percent (CPI1000F), carried forward from the latest month-end on or before `observation_date` |
| `cpi_period` | date | The month-end period of the CPI value shown in `cpi_yoy` |

## Caveats

- **CPI is carried forward, not point-in-time.** The `cpi_yoy` shown on a date
  is the latest month-end CPI value on or before that date. It is **not**
  necessarily the value that had been *published* by that date (publication
  lag). Do not use it for publication-timing analysis.
- **No forward fill for daily series.** `usd_zar` and `prime_rate` are null on
  days with no observation (weekends, public holidays, source gaps). Prime is
  a step series, so a null on a holiday does not mean the rate changed.
- **Revisions are kept in raw.** `raw.sarb_observations` is append-only; if the
  SARB revises a value, both versions are stored. `fct_observations` exposes
  the current version per (series, period). No period has more than one stored
  version so far.
- **Saturday prime rows** are unexplained and untested (see above).
- **Holiday seed ends in 2027** — the expected-missing check is only valid up
  to that date.
