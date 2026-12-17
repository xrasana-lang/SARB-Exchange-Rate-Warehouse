select 'fct_observations.value is not numeric, or the column is missing' as problem
where not exists (
    select 1
    from information_schema.columns
    where table_schema = '{{ ref("fct_observations").schema }}'
      and table_name = '{{ ref("fct_observations").identifier }}'
      and column_name = 'value'
      and data_type = 'numeric'
)
