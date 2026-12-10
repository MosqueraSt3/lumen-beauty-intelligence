-- Latest extraction of the DANE projections, with readable area codes and age groups.
with snapshot as (

    {{ latest_snapshot(source('dane', 'dane__population')) }}

)

select
    municipality_code,
    municipality,
    department,
    year,
    case area
        when 'Cabecera Municipal' then 'urban'
        when 'Centros Poblados y Rural Disperso' then 'rural'
        when 'Total' then 'total'
    end as area,
    sex,
    age,
    case
        when age < 15 then '0-14'
        when age < 25 then '15-24'
        when age < 35 then '25-34'
        when age < 45 then '35-44'
        when age < 55 then '45-54'
        when age < 65 then '55-64'
        else '65+'
    end as age_group,
    population,
    source_sha256
from snapshot
