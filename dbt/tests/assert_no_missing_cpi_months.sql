-- Fails with one row per calendar month missing from the monthly CPI series,
-- between the first and last month we hold.
-- Compares months, not exact dates, so month length never matters.

with cpi_range as (

    select
        series_code,
        date_trunc('month', min(period))::date as first_month,
        date_trunc('month', max(period))::date as last_month
    from {{ ref('stg_sarb_observations') }}
    where is_current
      and series_code = 'CPI1000F'
    group by series_code

),

expected as (

    select
        r.series_code,
        m::date as expected_month
    from cpi_range as r
    cross join lateral generate_series(r.first_month, r.last_month, interval '1 month') as m

),

observed as (

    select
        series_code,
        date_trunc('month', period)::date as observed_month
    from {{ ref('stg_sarb_observations') }}
    where is_current

)

select
    e.series_code,
    e.expected_month
from expected as e
left join observed as o
    on o.series_code = e.series_code
   and o.observed_month = e.expected_month
where o.observed_month is null
