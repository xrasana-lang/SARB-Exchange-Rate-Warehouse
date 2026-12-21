with usd as (
    select period, value from {{ ref('fct_observations') }} where series_code = 'EXCX135D'
),

prime as (
    select period, value from {{ ref('fct_observations') }} where series_code = 'MMRD000A'
),

cpi as (
    select period, value from {{ ref('fct_observations') }} where series_code = 'CPI1000F'
),

daily as (
    select period as observation_date, usd.value as usd_zar, prime.value as prime_rate
    from usd
    full outer join prime using (period)
)

select
    daily.observation_date,
    daily.usd_zar,
    daily.prime_rate,
    latest_cpi.value as cpi_yoy,
    latest_cpi.period as cpi_period
from daily
left join lateral (
    select period, value
    from cpi
    where cpi.period <= daily.observation_date
    order by period desc
    limit 1
) as latest_cpi on true
