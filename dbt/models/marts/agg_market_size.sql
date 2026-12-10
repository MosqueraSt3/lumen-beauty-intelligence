-- Size of the studio's market in urban Ibagué: women by age group per year, and the share of the core
-- market the studio already serves (snapshot year only). Competitor counts are computed live, never
-- stored (ADR 0006), so they are not part of this model.
with women as (

    select
        year,
        age_group,
        sum(population) as women
    from {{ ref('stg_dane__population') }}
    where municipality_code = '73001' and area = 'urban' and sex = 'female'
    group by year, age_group

),

core as (

    -- Core market: women aged 15 to 64.
    select
        year,
        sum(women) as core_women
    from women
    where age_group not in ('0-14', '65+')
    group by year

),

clients as (

    -- The snapshot date anchors "current year", so results do not depend on when the model runs.
    select
        count(*) filter (where completed_visits > 0) as served,
        year(max(as_of_date)) as as_of_year
    from {{ ref('dim_clients') }}

)

select
    women.year,
    women.age_group,
    women.women,
    core.core_women,
    case when women.year = clients.as_of_year then clients.served end as clients_served,
    case
        when women.year = clients.as_of_year
            then round(clients.served / core.core_women, 5)
    end as share_of_core_market
from women
inner join core using (year)
cross join clients
