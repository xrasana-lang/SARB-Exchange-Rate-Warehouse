select
    series_code,
    period,
    value,
    scale(value) as decimal_places
from {{ ref('fct_observations') }}
where scale(value) > 4
