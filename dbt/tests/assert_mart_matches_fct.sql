with expected as (
    select
        period as observation_date,
        max(value) filter (where series_code = 'EXCX135D') as usd_zar,
        max(value) filter (where series_code = 'MMRD000A') as prime_rate
    from {{ ref('fct_observations') }}
    where series_code in ('EXCX135D', 'MMRD000A')
    group by period
)

select *
from expected as e
full outer join {{ ref('mart_daily_indicators') }} as m
    on e.observation_date = m.observation_date
where e.observation_date is null
    or m.observation_date is null
    or e.usd_zar is distinct from m.usd_zar
    or e.prime_rate is distinct from m.prime_rate
