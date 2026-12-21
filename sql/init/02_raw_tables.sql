-- raw layer: append-only copy of what the SARB API returned.
-- One row per distinct record per series; a revised value becomes a new row.

CREATE TABLE IF NOT EXISTS raw.sarb_observations (
    raw_id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    series_code   TEXT        NOT NULL,
    payload       JSONB       NOT NULL,
    payload_hash  TEXT GENERATED ALWAYS AS (md5(payload::text)) STORED,
    source_url    TEXT        NOT NULL,
    load_id       UUID        NOT NULL,
    loaded_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_sarb_observations_series_hash UNIQUE (series_code, payload_hash)
);

COMMENT ON TABLE raw.sarb_observations IS
    'Untouched SARB API records plus load metadata. Append-only; revisions are kept as new rows.';

CREATE TABLE IF NOT EXISTS ops.etl_run_audit (
    run_id                  UUID PRIMARY KEY,
    started_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at            TIMESTAMPTZ,
    status                  TEXT NOT NULL DEFAULT 'running'
        CHECK (status IN ('running', 'success', 'failed')),
    backfill_from           DATE,
    fetched_observations    INTEGER NOT NULL DEFAULT 0
        CHECK (fetched_observations >= 0),
    inserted_rows           INTEGER NOT NULL DEFAULT 0
        CHECK (inserted_rows >= 0),
    revised_periods         INTEGER NOT NULL DEFAULT 0
        CHECK (revised_periods >= 0),
    dbt_test_result         TEXT,
    error_message           TEXT
);

COMMENT ON TABLE ops.etl_run_audit IS
    'One operational record per Prefect pipeline run, including status, metrics, and failure details.';

CREATE INDEX IF NOT EXISTS ix_etl_run_audit_started_at
    ON ops.etl_run_audit (started_at DESC);
