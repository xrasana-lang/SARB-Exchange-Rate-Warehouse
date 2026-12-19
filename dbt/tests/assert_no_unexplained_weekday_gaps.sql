-- Fails with one row per unexplained missing weekday in a daily series.
-- "Unexplained" = no current observation AND not a South African public
-- holiday (sa_public_holidays seed) AND not listed for that series in the
-- known_gaps seed.
-- Daily series only: CPI is monthly and gets its own test.

with daily_series as (

    select
        series_code,
        min(period) as first_date,
        max(period) as last_date
    from {{ ref('stg_sarb_observations') }}
    where is_current
      and series_code in ('EXCX135D', 'MMRD000A')
    group by series_code

),

expected as (

    select
        s.series_code,
        d::date as expected_date
    from daily_series as s
    cross join lateral generate_series(s.first_date, s.last_date, interval '1 day') as d
    where extract(isodow from d) < 6      -- Monday (1) to Friday (5)

),

observed as (

    select series_code, period
    from {{ ref('stg_sarb_observations') }}
    where is_current

)

select
    e.series_code,
    e.expected_date
from expected as e
left join observed as o
    on o.series_code = e.series_code
   and o.period = e.expected_date
left join {{ ref('known_gaps') }} as k
    on k.series_code = e.series_code
   and k.gap_date = e.expected_date
left join {{ ref('sa_public_holidays') }} as h
    on h.holiday_date = e.expected_date
where o.period is null
  and k.gap_date is null
  and h.holiday_date is null
