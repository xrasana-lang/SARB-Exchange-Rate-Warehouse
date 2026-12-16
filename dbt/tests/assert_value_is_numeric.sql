-- Fails if staging.stg_sarb_observations.value is not a NUMERIC column.
-- Written as "fail when no numeric column exists" so that a missing view or
-- renamed column also fails, instead of passing silently on zero rows.

select 'value is not a numeric column' as problem
where not exists (
    select 1
    from information_schema.columns
    where table_schema = '{{ target.schema }}'
      and table_name = 'stg_sarb_observations'
      and column_name = 'value'
      and data_type = 'numeric'
)
