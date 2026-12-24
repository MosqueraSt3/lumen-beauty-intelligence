with snapshot as (

    {{ latest_snapshot(source('bookings_db', 'bookings_db__bookings')) }}

)

select
    booking_id,
    client_key,
    staff_key,
    service_id,
    {{ to_bogota('starts_at') }} as starts_at_local,
    {{ to_bogota('ends_at') }} as ends_at_local,
    cast({{ to_bogota('starts_at') }} as date) as booked_on,
    lower(status) as status,
    is_retouch,
    price_charged,
    deposit_amount,
    fine_amount,
    lower(source) as booking_source,
    {{ to_bogota('created_at') }} as created_at_local,
    date_diff('day', cast({{ to_bogota('created_at') }} as date), cast({{ to_bogota('starts_at') }} as date))
        as lead_time_days,
    cast(extracted_at as date) as snapshot_on
from snapshot
