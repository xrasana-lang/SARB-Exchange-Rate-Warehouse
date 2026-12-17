-- Warehouse dimension: one row per SARB series we load.
-- Descriptive attributes come from the hand-written series_metadata seed.

select
    series_code,
    series_name,
    frequency,
    unit,
    description
from {{ ref('series_metadata') }}
