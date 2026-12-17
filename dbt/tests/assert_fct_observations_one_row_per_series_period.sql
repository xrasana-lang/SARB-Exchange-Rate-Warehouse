select
    series_code,
    period,
    count(*) as row_count
from {{ ref('fct_observations') }}
group by series_code, period
having count(*) > 1
