select
    series_code,
    period,
    value,
    raw_id,
    load_id,
    loaded_at
from {{ ref('stg_sarb_observations') }}
where is_current
