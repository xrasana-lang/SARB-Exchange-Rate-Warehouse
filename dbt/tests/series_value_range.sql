-- Semantic range guard per series. Values outside these bounds mean a
-- wrong series, a unit change (percent vs basis points), or corrupt data.
-- Bounds are deliberately loose: they catch swaps, not normal volatility.
select
    series_code,
    period,
    value
from {{ ref('fct_observations') }}
where
    (series_code = 'EXCX135D' and (value < 5 or value > 40))
    or (series_code = 'MMRD000A' and (value < 0 or value > 30))
    or (series_code = 'CPI1000F' and (value < -5 or value > 25))
