with snapshot as (

    {{ latest_snapshot(source('bookings_db', 'bookings_db__staff')) }}

)

select
    staff_key,
    is_active,
    is_partner,
    commission_pct
from snapshot
