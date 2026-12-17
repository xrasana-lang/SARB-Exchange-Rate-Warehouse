-- Fails with one row per stored version whose NUMERIC value equals the value of
-- the version before it (same series and period). Raw dedupes on payload text, so
-- a pure formatting change (5.4 vs 5.4000) is stored as a new row; a real revision
-- must change the value itself. numeric equality treats 5.4 and 5.4000 as equal.

with versions as (

    select
        raw_id,
        series_code,
        period,
        value,
        lag(value) over (
            partition by series_code, period
            order by loaded_at, raw_id
        ) as previous_value
    from {{ ref('stg_sarb_observations') }}

)

select
    raw_id,
    series_code,
    period,
    value,
    previous_value
from versions
where value = previous_value
