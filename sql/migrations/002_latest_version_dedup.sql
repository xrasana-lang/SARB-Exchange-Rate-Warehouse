ALTER TABLE raw.sarb_observations
    DROP CONSTRAINT IF EXISTS uq_sarb_observations_series_hash;

CREATE INDEX IF NOT EXISTS ix_sarb_observations_latest
    ON raw.sarb_observations (series_code, (payload->>'Period'), loaded_at DESC, raw_id DESC);
