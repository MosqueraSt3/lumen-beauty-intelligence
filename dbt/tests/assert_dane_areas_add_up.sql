-- DANE's "total" area must equal urban + rural for every municipality, year, sex and age.
with area_totals as (

    select
        municipality_code,
        year,
        sex,
        age,
        sum(population) filter (where area = 'total') as total,
        sum(population) filter (where area in ('urban', 'rural')) as parts
    from {{ ref('stg_dane__population') }}
    group by municipality_code, year, sex, age

)

select *
from area_totals
where total <> parts
