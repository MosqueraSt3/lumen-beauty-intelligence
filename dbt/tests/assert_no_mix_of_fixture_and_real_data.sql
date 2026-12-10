{{ config(tags=['google_places']) }}
-- Fails if fictional fixture rows and real API rows end up in the same warehouse.
select count(distinct is_offline_fixture) as kinds
from {{ ref('dim_competitors') }}
having count(distinct is_offline_fixture) > 1
