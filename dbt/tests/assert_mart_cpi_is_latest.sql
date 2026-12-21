select m.*
from {{ ref('mart_daily_indicators') }} as m
left join lateral (
    select period, value
    from {{ ref('fct_observations') }}
    where series_code = 'CPI1000F' and period <= m.observation_date
    order by period desc
    limit 1
) as c on true
where m.cpi_period is distinct from c.period
    or m.cpi_yoy is distinct from c.value
