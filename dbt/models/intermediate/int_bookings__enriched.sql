-- Bookings with their service family, revenue and the client's visit history within that family.
with bookings as (

    select * from {{ ref('stg_bookings_db__bookings') }}

),

services as (

    select * from {{ ref('stg_bookings_db__services') }}

),

families as (

    select * from {{ ref('service_families') }}

),

joined as (

    select
        bookings.*,
        services.service_name,
        services.category_name,
        services.duration_minutes,
        services.retouch_interval_days,
        families.service_family,
        families.family_label_es,
        families.expected_cycle_days,
        bookings.status = 'completed' as is_completed,
        case
            when bookings.status = 'completed' then bookings.price_charged
            when bookings.status = 'no_show' then bookings.fine_amount
            else 0
        end as revenue
    from bookings
    left join services on bookings.service_id = services.service_id
    left join families on services.category_slug = families.category_slug

)

select
    joined.*,
    -- Visit order and gap to the previous completed visit of the same family (refill cycle).
    case
        when joined.is_completed
            then
                row_number() over (
                    partition by joined.client_key, joined.service_family, joined.is_completed
                    order by joined.starts_at_local
                )
    end as family_visit_number,
    case
        when joined.is_completed
            then
                date_diff(
                    'day',
                    lag(joined.booked_on) over (
                        partition by joined.client_key, joined.service_family, joined.is_completed
                        order by joined.starts_at_local
                    ),
                    joined.booked_on
                )
    end as days_since_previous_family_visit
from joined
