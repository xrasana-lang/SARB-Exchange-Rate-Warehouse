# Macro-Economic & SARB Exchange Rate Warehouse

[![Tests](https://github.com/xrasana-lang/SARB-Exchange-Rate-Warehouse/actions/workflows/tests.yml/badge.svg)](https://github.com/xrasana-lang/SARB-Exchange-Rate-Warehouse/actions/workflows/tests.yml)
[![Pipeline](https://github.com/xrasana-lang/SARB-Exchange-Rate-Warehouse/actions/workflows/pipeline.yml/badge.svg)](https://github.com/xrasana-lang/SARB-Exchange-Rate-Warehouse/actions/workflows/pipeline.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A production-style, revision-aware data warehouse for South African macro-economic indicators from the South African Reserve Bank (SARB).

The pipeline incrementally ingests SARB observations, preserves raw API responses, tracks revised values without overwriting history, and publishes tested analytical models for exchange rates, prime lending rates, and CPI.

This project demonstrates an end-to-end data engineering workflow using Python, PostgreSQL, S3-compatible object storage, dbt, Prefect, Docker, and GitHub Actions.

## Why this project is interesting

- **Revision-aware ingestion:** SARB revisions are retained as new raw records and the current version is identified in staging.
- **Idempotent incremental loads:** lookback windows detect recent revisions and a record is stored only when it differs from the latest stored version of its period.
- **Layered warehouse design:** append-only raw data flows through dbt staging into warehouse facts, dimensions, and a daily indicators mart.
- **Reproducible operations:** the same pipeline runs locally with Docker Compose or on a scheduled GitHub Actions workflow.
- **Data quality built in:** pytest, PostgreSQL integration tests, dbt tests, and source-freshness checks run as part of the workflow.

## Portfolio showcase

See the [portfolio showcase](docs/portfolio-showcase.md) for a real 2025 SARB source snapshot, warehouse model diagram, example analytical queries, and the project’s key engineering decisions.

![SARB macroeconomic indicators for 2025](docs/assets/sarb-indicators-2025.png)

The project currently loads and models:

- USD/ZAR exchange rates (`EXCX135D`)
- Prime lending rate (`MMRD000A`)
- Consumer Price Index (CPI) (`CPI1000F`)

The pipeline uses Python for ingestion, Prefect for workflow orchestration, PostgreSQL for storage, and dbt for transformation and data-quality testing.

> **Status:** Work in progress.

## Architecture

```mermaid
flowchart TD
    api[SARB Web API] --> loader[Python loader]
    loader -->|1. store response| objects[(Object storage)]
    loader -->|2. insert new rows| raw
    subgraph db [PostgreSQL]
        raw[raw: append-only] --> staging[staging: dbt view]
        staging --> warehouse[warehouse: fct_observations and dim_series]
        warehouse --> mart[mart_daily_indicators]
    end
```

Prefect runs the load, dbt seed, run, test and freshness check in order.

| Run | Started by | PostgreSQL | Object storage |
|---|---|---|---|
| Local | By hand or Prefect schedule | Postgres container | SeaweedFS container |
| Hosted | GitHub Actions, by hand or schedule | Neon | Neon Object Storage |

The raw layer is append-only. If SARB revises an observation, the revised API record is stored as a new row rather than overwriting the previous version. The staging layer identifies the current version of each series and period.

Every API response is also kept as an object in S3-compatible storage before the PostgreSQL write. Locally this is a SeaweedFS container in Docker Compose; the scheduled run points the same code at Neon Object Storage by changing settings only, because the endpoint, keys and bucket come from environment settings. Object keys have the form `raw/sarb/<series_code>/<yyyy>/<mm>/<dd>/<load_id>.json`, where the date is the load date and each pipeline run has its own `load_id`, so a later run never overwrites an earlier run's objects. A task retry within the same run reuses the ID and can overwrite that run's objects.

Each Prefect run is recorded in `ops.etl_run_audit`. The audit record stores the run status, duration timestamps, fetched observation count, inserted row count, revised-period count, dbt test summary, and any failure message. This makes scheduled runs inspectable without relying only on GitHub Actions logs.

## Project Goals

- Incremental ingestion of SARB time-series data
- Idempotent loads that are safe to re-run
- Lookback windows to detect recently revised observations
- Optional historical backfills
- Data-quality testing with dbt and pytest
- Historical tracking of revised values
- Reproducible local development with Docker Compose
- Prefect orchestration with retries and run summaries

## Technology Stack

- Python 3.14+
- PostgreSQL 17
- pandas
- requests
- psycopg
- boto3
- Prefect
- dbt-postgres
- pytest
- Docker and Docker Compose
- SeaweedFS (local S3-compatible object storage)
- GitHub Actions
- uv for dependency and environment management

## Repository Structure

```text
SARB-Exchange-Rate-Warehouse/
├── .github/
│   └── workflows/
│       ├── pipeline.yml          # Scheduled pipeline run
│       └── tests.yml             # GitHub Actions test workflow
├── dbt/
│   ├── macros/                   # Custom dbt macros
│   ├── models/
│   │   ├── staging/              # Typed and cleaned views
│   │   └── warehouse/            # Analytics-ready tables
│   └── dbt_project.yml
├── sql/
│   └── init/
│       ├── 01_schemas.sql        # Database schemas
│       └── 02_raw_tables.sql     # Raw SARB table and run audit table
├── src/
│   ├── explore_history.py        # Historical/revision exploration
│   ├── explore_sarb.py           # SARB API exploration and constants
│   ├── load_raw.py               # Incremental and backfill loader
│   ├── raw_storage.py            # Object keys, S3 client and upload helpers
│   ├── sarb_flow.py              # Prefect pipeline flow
│   └── serve_sarb_flow.py        # Prefect deployment entry point
├── tests/
│   ├── test_load_command.py
│   ├── test_load_raw.py
│   ├── test_load_raw_db.py
│   ├── test_raw_storage.py
│   ├── test_raw_storage_client.py
│   └── test_sarb_flow.py
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── pyproject.toml
└── uv.lock
```

## Getting Started

### Prerequisites

Install the following tools before starting:

- Git
- Python 3.14 or later
- [uv](https://docs.astral.sh/uv/)
- Docker with Docker Compose
- Access to the SARB Web API

### Clone the Repository

```bash
git clone https://github.com/xrasana-lang/SARB-Exchange-Rate-Warehouse.git
cd SARB-Exchange-Rate-Warehouse
```

### Install Dependencies

```bash
uv sync
```

### Configure the Environment

Copy the example environment file:

```bash
cp .env.example .env
```

Update `.env` with your local PostgreSQL settings:

```env
POSTGRES_USER=warehouse_user
POSTGRES_PASSWORD=change_me
POSTGRES_DB=sarb_warehouse
POSTGRES_PORT=5432
S3_ENDPOINT_URL=http://localhost:8333
S3_ACCESS_KEY=change_me
S3_SECRET_KEY=change_me_too
S3_BUCKET=sarb-raw
S3_REGION=us-east-1
```

The `S3_` settings point the loader at the local S3-compatible server. Inside Docker Compose the pipeline container overrides `S3_ENDPOINT_URL` to `http://s3:8333`. The scheduled GitHub Actions run sets it to the Neon storage endpoint.

Do not commit `.env` or real credentials to GitHub.

## Running with Docker Compose

Docker Compose starts PostgreSQL, a local S3-compatible object store (SeaweedFS), a Prefect server, and the pipeline service:

```bash
docker compose up --build
```

The PostgreSQL database is exposed on the port configured by `POSTGRES_PORT`. The Prefect server is exposed on port `4200`:

```text
http://localhost:4200
```

To stop the services:

```bash
docker compose down
```

To stop the services and remove the local database volumes:

```bash
docker compose down -v
```

The last command permanently removes the local PostgreSQL, Prefect and object-storage data volumes.

### Inspecting pipeline runs

After the initial database setup, inspect the latest pipeline runs with:

```sql
select
    run_id,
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

## Running the Raw Loader

The raw loader connects to PostgreSQL, fetches SARB observations, and writes them to `raw.sarb_observations` in one transaction.

SARB requests use a 30-second timeout and a bounded retry policy for transient connection/read failures and HTTP 429, 500, 502, 503, and 504 responses. The loader validates that each response is a JSON list of objects before storing it; malformed or unexpected responses fail the run rather than entering the raw layer.

Run an initial load, using the default start date of `2020-01-01`:

```bash
uv run --env-file .env python src/load_raw.py
```

Specify a different first-load start date:

```bash
uv run --env-file .env python src/load_raw.py 2022-01-01
```

Run a historical backfill from a specific date:

```bash
uv run --env-file .env python src/load_raw.py --backfill-from 2010-01-01
```

Normal incremental loads re-fetch a lookback window before the newest stored observation. This allows the pipeline to detect revised values while remaining safe to run repeatedly.

After fetching and before the PostgreSQL write, the loader creates the bucket if it is missing and stores each series' response as an object. If object storage is unreachable the run fails before anything is written to PostgreSQL; if PostgreSQL fails after the upload, the leftover object is harmless because its key contains that run's `load_id`.

## Running the Prefect Pipeline

The Prefect flow runs the pipeline steps in order:

1. Load raw SARB observations
2. Run dbt seeds
3. Build dbt models
4. Run dbt tests
5. Check source freshness
6. Log a run summary

Run the pipeline once:

```bash
uv run --env-file .env python src/sarb_flow.py
```

Run the pipeline with a historical backfill:

```bash
uv run --env-file .env python src/sarb_flow.py --backfill-from 2010-01-01
```

The raw loading task has retry behaviour configured in Prefect. A failed step fails the flow and is recorded by Prefect.

## dbt Transformations

The dbt project is located in `dbt/`. Staging models are materialised as views, while warehouse models are materialised as tables in the `warehouse` schema.

From the repository root, run:

```bash
uv run dbt debug --project-dir dbt --profiles-dir dbt
uv run dbt seed --project-dir dbt --profiles-dir dbt
uv run dbt run --project-dir dbt --profiles-dir dbt
uv run dbt test --project-dir dbt --profiles-dir dbt
uv run dbt source freshness --project-dir dbt --profiles-dir dbt
```

The staging layer includes tests for null values, uniqueness, and accepted SARB series codes. The source freshness configuration warns when raw data is more than four days old and errors when it is more than seven days old.

## Data Model

The main raw source is `raw.sarb_observations`.

The dbt staging model, `stg_sarb_observations`, provides typed and cleaned observations with:

- Source row lineage through `raw_id`
- SARB `series_code`
- Observation `period`
- Numeric `value`
- `is_current` to identify the newest stored version for each series and period

The warehouse layer contains dimensional and fact models, including `dim_series` and `fct_observations`.

### Daily indicators mart

`warehouse.mart_daily_indicators` has one row per date with a USD/ZAR or prime lending rate value, with columns `observation_date`, `usd_zar`, `prime_rate`, `cpi_yoy` and `cpi_period`.

- A missing daily value stays empty; values are not carried forward.
- `cpi_yoy` is from the latest CPI month ending on or before the date. CPI is published after the month it describes, so do not read the column as what was known on that date.

## Testing

Run the complete test suite:

```bash
uv run pytest -v
```

Some tests require a running PostgreSQL database. The GitHub Actions workflow provisions PostgreSQL 17, initialises the raw schema and tables, and then runs the tests on pushes and pull requests targeting `main`.

## Continuous Integration

GitHub Actions is configured in `.github/workflows/tests.yml`.

The workflow:

1. Starts a PostgreSQL 17 service
2. Installs uv
3. Installs locked dependencies with `uv sync --frozen`
4. Creates the raw database schema and tables
5. Runs `uv run pytest -v`

### Scheduled pipeline

`.github/workflows/pipeline.yml` builds the Docker image and runs the Prefect flow against a hosted Neon database (PostgreSQL 17) and Neon Object Storage. It can be started by hand and is scheduled for 16:07 UTC (18:07 South African time) on weekdays.

Connection settings are stored as GitHub Actions secrets: `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `PGSSLMODE`, `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET` and `S3_REGION`.

The project was first planned for AWS. Sign-up asked for card details, so it uses services that did not require a card. It has not been tested on AWS.

#### Setting up the hosted environment

1. In Neon, create a project in a region that offers Object Storage (this project uses US East). Set the Postgres version to 17.
2. Run `sql/init/01_schemas.sql`, then `sql/init/02_raw_tables.sql`, against the new database, for example in the Neon SQL Editor. The workflow does not apply these files, so run any newly added statements by hand when they change. The current statements use `IF NOT EXISTS` or `IF EXISTS`, so running them again is safe, but it does not alter tables that already exist.
3. Create a storage credential with the `storage:read` and `storage:write` scopes.
4. Add these GitHub Actions secrets to the repository:

| Secret | Value |
|---|---|
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | From the direct (not pooled) connection string; the port is 5432 |
| `PGSSLMODE` | `require` |
| `S3_ENDPOINT_URL` | The branch storage endpoint |
| `S3_ACCESS_KEY`, `S3_SECRET_KEY` | From the storage credential |
| `S3_BUCKET` | `sarb-raw` (the loader creates it if missing) |
| `S3_REGION` | The region of the Neon project, such as `us-east-1` |

5. In the Actions tab, run the `pipeline` workflow by hand. On an empty database it loads history from 2020-01-01. Check the log for the `Run summary` line.

## Data Source

The project retrieves time-series observations from the South African Reserve Bank Web API. The API response is stored in the raw layer together with the series code, source URL, load ID, and ingestion metadata.

The project is currently focused on the following series:

| Series code | Indicator | Frequency |
|---|---|---|
| `EXCX135D` | USD/ZAR exchange rate | Daily |
| `MMRD000A` | Prime lending rate | Daily |
| `CPI1000F` | Consumer Price Index | Monthly |

SARB may revise historical observations. This project stores each change from the latest version, including a value changed back, so revisions can be identified and analysed.

## Known Limitations

- The project is still under active development.
- The current series coverage is limited to the three configured SARB series.
- A working PostgreSQL database is required for ingestion and database integration tests.
- The Prefect UI configuration in `docker-compose.yml` includes environment-specific forwarding settings that may need adjustment outside GitHub Codespaces.
- Scheduled GitHub Actions runs can start late, and GitHub disables schedules in public repositories after 60 days without activity.
- Prefect run history from the scheduled run is not kept; the GitHub Actions log is the record.
- Each loader run stores one new object per series, even when nothing changed, and there is no clean-up or lifecycle rule yet.
- The local S3 server uses development credentials over plain HTTP and is for development only.
- Ingestion needs the object store to be reachable; the Prefect load task retries, then fails the run.
- No license has been specified in the repository yet.

## Roadmap

- [x] Store raw API responses in S3-compatible object storage
- [x] Run the pipeline outside the development machine (GitHub Actions and Neon)
- [x] Add a daily mart of exchange rate, prime rate and CPI
- [ ] Expand SARB series coverage
- [ ] Add more warehouse dimensions and facts
- [ ] Improve production deployment documentation
- [ ] Add pipeline monitoring and alerting
- [ ] Add visualisations or a reporting layer
- [ ] Add more end-to-end database tests
- [ ] Document the production Prefect deployment process
- [ ] Choose and add an open-source license

## Contributing

Contributions and suggestions are welcome.

1. Fork the repository.
2. Create a feature branch:

   ```bash
   git checkout -b feature/your-feature
   ```

3. Make your changes.
4. Run the test suite:

   ```bash
   uv run pytest -v
   ```

5. Commit and push your changes.
6. Open a pull request against `main`.

Please do not commit credentials, local `.env` files, database dumps, or generated build artefacts.

## Security and Credentials

Keep database passwords, API keys, tokens, and other secrets outside the repository. Use `.env.example` only as a template and store real values in a local `.env` file or a secure deployment secret manager.

If you discover a security issue, please contact the repository owner privately rather than opening a public issue with sensitive details.

## Author

Created and maintained by [Xolani Rasana](https://github.com/xrasana-lang).

## Repository

[https://github.com/xrasana-lang/SARB-Exchange-Rate-Warehouse](https://github.com/xrasana-lang/SARB-Exchange-Rate-Warehouse)
