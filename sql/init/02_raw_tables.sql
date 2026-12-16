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
    