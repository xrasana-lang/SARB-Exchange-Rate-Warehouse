# Portfolio Showcase

This page shows what the SARB Exchange Rate Warehouse produces and why the design matters.

## Source snapshot

The chart and CSV below were generated from the public SARB Web API for **1 January to 31 December 2025**. They are a representative source snapshot for documentation; the production pipeline stores the complete API responses in object storage and loads the observations into PostgreSQL.

![SARB macroeconomic indicators for 2025](assets/sarb-indicators-2025.png)

[Download the 2025 SARB sample snapshot](assets/sarb-indicators-2025.csv)

| Series | Observations | Date range | Minimum | Maximum |
|---|---:|---|---:|---:|
| USD/ZAR (`EXCX135D`) | 250 | 2025-01-02 to 2025-12-31 | 16.5980 | 19.6910 |
| Prime lending rate (`MMRD000A`) | 250 | 2025-01-02 to 2025-12-31 | 10.2500 | 11.2500 |
| CPI year-on-year (`CPI1000F`) | 12 | 2025-01-31 to 2025-12-31 | 2.7000 | 3.6000 |

## Warehouse model

```mermaid
flowchart LR
    api[SARB Web API] --> response[Raw API response]
    response --> object[(S3-compatible object storage)]
    response --> raw[(raw.sarb_observations)]
    raw --> staging[stg_sarb_observations]
    staging --> fact[fct_observations]
    staging --> revisions[fct_observation_revisions]
    staging --> dim[dim_series]
    fact --> mart[mart_daily_indicators]
```

The raw table is append-only. A revised SARB observation is stored as another raw row, while the staging model marks the latest version for each `(series_code, period)` pair with `is_current`. The warehouse fact table exposes current observations; the raw layer retains the history needed for audit and revision analysis.

The `fct_observation_revisions` model turns that history into an analyst-friendly table: one row per revised period, with previous and current values, change measures, version count, and current-row lineage.

## Example analytical queries

### Read the current daily indicator mart

```sql
select
    observation_date,
    usd_zar,
    prime_rate,
    cpi_yoy,
    cpi_period
from warehouse.mart_daily_indicators
where observation_date between date '2025-01-01' and date '2025-12-31'
order by observation_date;
```

### Find periods with multiple stored versions

```sql
select
    series_code,
    payload->>'Period' as period,
    count(*) as version_count
from raw.sarb_observations
 group by series_code, payload->>'Period'
having count(*) > 1
order by period, series_code;
```

### Inspect the current warehouse grain

```sql
select
    series_code,
    period,
    value,
    raw_id,
    load_id,
    loaded_at
from warehouse.fct_observations
order by period desc, series_code
limit 20;
```

### Analyse revised observations

```sql
select
    series_code,
    period,
    previous_value,
    current_value,
    absolute_change,
    percent_change,
    revision_count,
    latest_loaded_at
from warehouse.fct_observation_revisions
order by latest_loaded_at desc;
```

## Engineering decisions demonstrated

- **Incremental loading:** each series uses a lookback window so recent revisions can be detected without reloading all history.
- **Idempotency:** duplicate payloads are ignored by a database uniqueness constraint, making reruns safe.
- **Lineage:** warehouse rows retain `raw_id` and `load_id` links back to ingestion metadata.
- **Raw preservation:** API responses are stored before PostgreSQL writes, supporting replay and auditability.
- **Data quality:** pytest, PostgreSQL integration tests, dbt assertions, and source-freshness checks run in CI.
- **Reproducibility:** Docker Compose provides local PostgreSQL, Prefect, and S3-compatible object storage.
- **Operational audit:** `ops.etl_run_audit` records run status, row counts, revisions, dbt results, and failure messages.
- **Revision analysis:** `fct_observation_revisions` exposes the latest change for each revised observation without losing raw history.

### Inspect the latest pipeline runs

```sql
select
    started_at,
    completed_at,
    status,
    fetched_observations,
    inserted_rows,
    revised_periods,
    dbt_test_result,
    error_message
from ops.etl_run_audit
order by started_at desc
limit 10;
```

## Important semantic caveat

`cpi_yoy` is carried forward from the latest CPI period on or before each daily observation. It is not a publication-timing or real-time-vintage measure because the current source model does not include CPI release dates. The full interpretation is documented in the [data dictionary](data_dictionary.md).
