-- Expected refill cycle (seed) vs. the cycle clients actually follow, and repeat rate, per family.
with cycles as (

    select * from {{ ref('int_family_cycles') }}

),

clients as (

    select
        service_family,
        client_key,
        count(*) as visits
    from {{ ref('fct_bookings') }}
    where is_completed and service_family <> 'add_ons'
    group by all

),

repeat_rates as (

    select
        service_family,
        count(*) as clients,
        round(avg((visits >= 2)::int), 3) as repeat_rate
    from clients
    group by service_family

)

select
    cycles.*,
    coalesce(repeat_rates.clients, 0) as clients,
    repeat_rates.repeat_rate
from cycles
left join repeat_rates using (service_family)
