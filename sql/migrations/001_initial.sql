CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS warehouse;
CREATE SCHEMA IF NOT EXISTS ops;

CREATE TABLE IF NOT EXISTS raw.sarb_observations (
    raw_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    series_code   TEXT        NOT NULL,
    payload       JSONB       NOT NULL,
    payload_hash  TEXT GENERATED ALWAYS AS (md5(payload::text)) STORED,
    source_url    TEXT        NOT NULL,
    load_id       UUID        NOT NULL,
    loaded_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS ops.etl_run_audit (
    run_id                  UUID PRIMARY KEY,
    started_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at            TIMESTAMPTZ,
    status                  TEXT NOT NULL DEFAULT 'running'
        CHECK (status IN ('running', 'success', 'failed')),
    backfill_from           DATE,
    fetched_observations    INTEGER NOT NULL DEFAULT 0 CHECK (fetched_observations >= 0),
    inserted_rows           INTEGER NOT NULL DEFAULT 0 CHECK (inserted_rows >= 0),
    revised_periods         INTEGER NOT NULL DEFAULT 0 CHECK (revised_periods >= 0),
    dbt_test_result         TEXT,
    error_message           TEXT
);

CREATE INDEX IF NOT EXISTS ix_etl_run_audit_started_at
    ON ops.etl_run_audit (started_at DESC);
