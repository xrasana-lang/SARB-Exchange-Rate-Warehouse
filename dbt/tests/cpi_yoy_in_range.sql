-- cpi_yoy must be a plausible year-over-year inflation percentage.
-- Fails if any non-null value falls outside -5 to 25.
select
    observation_date,
    cpi_yoy
from {{ ref('mart_daily_indicators') }}
where cpi_yoy is not null
  and (cpi_yoy < -5 or cpi_yoy > 25)
