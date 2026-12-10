with snapshot as (

    {{ latest_snapshot(source('bookings_db', 'bookings_db__clients')) }}

)

select
    client_key,
    cast({{ to_bogota('created_at') }} as date) as signed_up_on
from snapshot
