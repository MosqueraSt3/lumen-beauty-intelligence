-- Each fortnight's finances next to the bookings of the same days, to check the supplies fund and that every
-- completed booking was registered as income (ADR 0008).
with booked as (

    select
        report_id,
        count(*) as completed_bookings,
        sum(revenue) as booked_revenue
    from {{ ref('int_bookings__costed') }}
    group by report_id

)

select
    cast(fortnights.year as integer) as fortnight_year,
    cast(fortnights.month as integer) as fortnight_month,
    cast(fortnights.period as integer) as fortnight,
    cast(fortnights.period_start as date) as period_start,
    cast(fortnights.registered_income as double) as registered_income,
    cast(coalesce(booked.booked_revenue, 0) as double) as booked_revenue,
    cast(coalesce(booked.completed_bookings, 0) as bigint) as completed_bookings,
    cast(fortnights.commissions as double) as commissions,
    cast(fortnights.fixed_expenses as double) as fixed_expenses,
    cast(fortnights.net as double) as net,
    cast(fortnights.supplies_pct as double) as supplies_pct,
    cast(fortnights.supplies_allocation as double) as supplies_allocation,
    cast(fortnights.supplies_allocation / fortnights.registered_income as double) as supplies_share_of_income,
    cast(fortnights.supplies_deductions as double) as supplies_deductions,
    cast(fortnights.savings as double) as savings,
    cast(fortnights.reinvestment as double) as reinvestment,
    cast(fortnights.owner_share as double) as owner_share
from {{ ref('int_finance__fortnights') }} as fortnights
left join booked using (report_id)
