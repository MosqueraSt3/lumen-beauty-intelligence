-- Completed bookings and revenue for every calendar day in the observed period (zero-filled), so averages
-- per day are not biased toward days that happened to have bookings.
with bookings as (

    select * from {{ ref('fct_bookings') }}
    where is_completed

),

period as (

    -- From the first month with real activity (10+ bookings) to the last snapshot.
    select
        min(booked_month) as from_month,
        max(snapshot_on) as to_date
    from (
        select
            booked_month,
            snapshot_on,
            count(*) over (partition by booked_month) as month_bookings
        from bookings
    )
    where month_bookings >= 10

),

daily as (

    select
        booked_on,
        count(*) as completed_bookings,
        sum(revenue) as revenue
    from bookings
    group by booked_on

)

select
    calendar.*,
    coalesce(daily.completed_bookings, 0) as completed_bookings,
    coalesce(daily.revenue, 0) as revenue
from {{ ref('int_calendar_days') }} as calendar
cross join period
left join daily on calendar.calendar_date = daily.booked_on
where calendar.calendar_date >= period.from_month and calendar.calendar_date < period.to_date
