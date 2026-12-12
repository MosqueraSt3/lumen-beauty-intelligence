with snapshot as (

    {{ latest_snapshot(source('bookings_db', 'bookings_db__daily_incomes')) }}

)

select
    report_id,
    staff_key,
    income_date,
    amount
from snapshot
