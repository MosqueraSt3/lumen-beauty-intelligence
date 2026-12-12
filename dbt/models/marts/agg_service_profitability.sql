-- What each service leaves the studio, per booking and per hour, over the fortnights with finances (ADR 0008).
select
    cast(service_id as varchar) as service_id,
    cast(any_value(service_name) as varchar) as service_name,
    cast(any_value(service_family) as varchar) as service_family,
    cast(any_value(family_label_es) as varchar) as family_label_es,
    cast(count(*) as bigint) as bookings,
    cast(sum(hours) as double) as hours,
    cast(sum(revenue) as double) as revenue,
    cast(sum(commission) as double) as commission,
    cast(sum(supplies_cost) as double) as supplies_cost,
    cast(sum(fixed_cost) as double) as fixed_cost,
    cast(sum(revenue - commission - supplies_cost - fixed_cost) as double) as margin,
    cast(sum(revenue - commission - supplies_cost - fixed_cost) / count(*) as double) as margin_per_booking,
    cast(sum(revenue - commission - supplies_cost - fixed_cost) / nullif(sum(hours), 0) as double)
        as margin_per_hour,
    cast(sum(revenue - commission - supplies_cost - fixed_cost) / nullif(sum(revenue), 0) as double)
        as margin_rate,
    cast(min(booked_on) as date) as first_booking_on,
    cast(max(booked_on) as date) as last_booking_on
from {{ ref('int_bookings__costed') }}
group by service_id
