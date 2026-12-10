-- Bookings in the 14 days before each commercial date inside the observed period, against the average
-- 14-day window. With few months of data this is a hint, not a measurement: see `completed_bookings`.
with days as (

    select * from {{ ref('int_daily_activity') }}

),

baseline as (

    select avg(completed_bookings) * 14 as bookings_per_14_days from days

),

period as (

    select
        min(calendar_date) as from_date,
        max(calendar_date) as to_date
    from days

),

events as (

    select events.*
    from {{ ref('commercial_events') }} as events
    cross join period
    where events.event_date - 14 >= period.from_date and events.event_date <= period.to_date

)

select
    events.event_id,
    events.event_key,
    events.event_name_es,
    events.event_date,
    sum(days.completed_bookings) as completed_bookings,
    round(any_value(baseline.bookings_per_14_days), 1) as baseline_bookings,
    round(sum(days.completed_bookings) / nullif(any_value(baseline.bookings_per_14_days), 0), 2) as uplift
from events
cross join baseline
inner join days on days.calendar_date between events.event_date - 14 and events.event_date - 1
group by events.event_id, events.event_key, events.event_name_es, events.event_date
