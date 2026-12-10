-- One row per staff member and day the studio opened that member's agenda.
with snapshot as (

    {{ latest_snapshot(source('bookings_db', 'bookings_db__availability_slots')) }}

)

select
    slot_id,
    staff_key,
    slot_date,
    isodow(slot_date) as iso_weekday,
    is_blocked,
    date_diff('minute', cast(start_time as time), cast(end_time as time)) / 60.0 as open_hours
from snapshot
