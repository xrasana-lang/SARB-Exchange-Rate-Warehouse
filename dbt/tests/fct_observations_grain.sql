-- One row per (series_code, period) must hold in the warehouse fact table.
-- Fails if any (series_code, period) pair appears more than once.
select
    series_code,
    period,
    count(*) as row_count
from {{ ref('fct_observations') }}
group by 1, 2
having count(*) > 1
