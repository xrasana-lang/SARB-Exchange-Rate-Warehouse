-- staging layer: typed, trimmed view over raw.sarb_observations.
-- Keeps all stored versions of each (series, period); is_current marks the newest.

CREATE OR REPLACE VIEW staging.sarb_observations AS
SELECT
    raw_id,
    series_code,
    (payload->>'Period')::timestamp::date    AS period,
    (payload->>'Value')::numeric             AS value,
    btrim(payload->>'Timeseries')            AS series_name,
    btrim(payload->>'Description')           AS description,
    payload->>'FormatNumber'                 AS format_number,
    payload->>'FormatDate'                   AS format_date,
    load_id,
    loaded_at,
    row_number() OVER (
        PARTITION BY series_code, (payload->>'Period')::timestamp::date
        ORDER BY loaded_at DESC, raw_id DESC
    ) = 1                                    AS is_current
FROM raw.sarb_observations;

COMMENT ON VIEW staging.sarb_observations IS
    'Typed view of raw SARB records. One row per stored version; is_current = newest version of that series and period.';
    