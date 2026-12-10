-- Demand per weekday and start hour, and how full the agenda is per weekday (booked vs. open hours).
with bookings as (

    select * from {{ ref('fct_bookings') }}
    where is_completed

),

slots as (

    select * from {{ ref('stg_bookings_db__availability_slots') }}
    where not is_blocked

),

period as (

    select
        min(booked_on) as from_date,
        max(booked_on) as to_date
    from bookings

),

open_hours as (

    select
        slots.iso_weekday,
        sum(slots.open_hours) as open_hours
    from slots
    cross join period
    where slots.slot_date between period.from_date and period.to_date
    group by slots.iso_weekday

),

booked as (

    select
        iso_weekday,
        start_hour,
        count(*) as completed_bookings,
        sum(duration_minutes) / 60.0 as booked_hours,
        sum(revenue) as revenue
    from bookings
    group by all

)

select
    booked.iso_weekday,
    booked.start_hour,
    booked.completed_bookings,
    booked.booked_hours,
    booked.revenue,
    open_hours.open_hours as weekday_open_hours,
    round(
        sum(booked.booked_hours) over (partition by booked.iso_weekday) / nullif(open_hours.open_hours, 0),
        3
    ) as weekday_utilisation
from booked
left join open_hours using (iso_weekday)
