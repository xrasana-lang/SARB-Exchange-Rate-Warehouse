-- Staging: typed, trimmed view over raw.sarb_observations.
-- Keeps every stored version of each (series, period); is_current marks the newest.

with source as (

    select
        raw_id,
        series_code,
        payload,
        (payload->>'Period')::timestamp::date as period,
        load_id,
        loaded_at
    from {{ source('raw', 'sarb_observations') }}

)

select
    raw_id,
    series_code,
    period,
    (payload->>'Value')::numeric       as value,
    btrim(payload->>'Timeseries')      as series_name,
    btrim(payload->>'Description')     as description,
    payload->>'FormatNumber'           as format_number,
    payload->>'FormatDate'             as format_date,
    load_id,
    loaded_at,
    row_number() over (
        partition by series_code, period
        order by loaded_at desc, raw_id desc
    ) = 1                              as is_current
from source
