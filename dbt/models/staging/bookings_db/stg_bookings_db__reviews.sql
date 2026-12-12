with snapshot as (

    {{ latest_snapshot(source('bookings_db', 'bookings_db__reviews')) }}

)

select
    review_id,
    booking_id,
    staff_key,
    rating,
    {{ to_bogota('created_at') }} as reviewed_at_local,
    cast(extracted_at as date) as snapshot_on
from snapshot
