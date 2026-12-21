-- Warehouse revision fact: one row per series and period that has been revised.
-- The raw layer retains every version; this model makes the latest change easy to query.

with versioned as (

    select
        series_code,
        period,
        value,
        raw_id,
        load_id,
        loaded_at,
        lag(value) over (
            partition by series_code, period
            order by loaded_at, raw_id
        ) as previous_value,
        count(*) over (
            partition by series_code, period
        ) as revision_count,
        min(loaded_at) over (
            partition by series_code, period
        ) as first_loaded_at,
        row_number() over (
            partition by series_code, period
            order by loaded_at desc, raw_id desc
        ) as latest_version
    from {{ ref('stg_sarb_observations') }}

)

select
    series_code || '|' || period::text as revision_key,
    series_code,
    period,
    previous_value,
    value as current_value,
    revision_count,
    first_loaded_at,
    loaded_at as latest_loaded_at,
    raw_id as current_raw_id,
    load_id as current_load_id,
    value - previous_value as absolute_change,
    case
        when previous_value = 0 then null
        else (value - previous_value) / abs(previous_value) * 100
    end as percent_change
from versioned
where revision_count > 1
  and latest_version = 1
