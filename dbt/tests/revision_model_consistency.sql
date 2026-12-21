-- A revision row must represent at least two stored versions and have lineage.
select *
from {{ ref('fct_observation_revisions') }}
where revision_count < 2
   or current_raw_id is null
