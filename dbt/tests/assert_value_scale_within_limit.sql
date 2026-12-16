-- Fails with one row per observation whose value has more than 4 decimal places.
-- The SARB API has returned at most 4 (e.g. 5.4000, 10.7500); more suggests a
-- format change or a loader problem. scale() is Postgres's count of decimal digits.

select
    raw_id,
    series_code,
    period,
    value
from {{ ref('stg_sarb_observations') }}
where scale(value) > 4
