-- Fixed expenses per fortnight: amounts only, the names are not read (ADR 0008).
with snapshot as (

    {{ latest_snapshot(source('bookings_db', 'bookings_db__report_expenses')) }}

)

select
    expense_id,
    report_id,
    amount
from snapshot
