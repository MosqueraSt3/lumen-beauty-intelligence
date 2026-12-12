-- Completed bookings in fortnights with finances, with what each one costs the studio (ADR 0008):
-- the staff commission, a share of the fortnight's supplies allocation in proportion to its revenue (the
-- studio's own rule for restocking), and a share of the fixed expenses in proportion to its hours.
with fortnights as (

    select * from {{ ref('int_finance__fortnights') }}

),

bookings as (

    select
        enriched.booking_id,
        enriched.booked_on,
        enriched.service_id,
        enriched.service_name,
        enriched.service_family,
        enriched.family_label_es,
        enriched.revenue,
        enriched.duration_minutes / 60.0 as hours,
        fortnights.report_id,
        fortnights.supplies_allocation,
        fortnights.fixed_expenses,
        case
            when coalesce(staff.is_partner, false) then 0
            else enriched.revenue * coalesce(staff.commission_pct, 0) / 100
        end as commission
    from {{ ref('int_bookings__enriched') }} as enriched
    inner join fortnights
        on enriched.booked_on between fortnights.period_start and fortnights.period_end
    left join {{ ref('stg_bookings_db__staff') }} as staff on enriched.staff_key = staff.staff_key
    where enriched.is_completed

)

select
    booking_id,
    booked_on,
    report_id,
    service_id,
    service_name,
    service_family,
    family_label_es,
    revenue,
    hours,
    commission,
    -- A negative allocation (a fortnight with a loss) sets nothing aside: no supplies cost is charged
    greatest(supplies_allocation, 0) * revenue / nullif(sum(revenue) over (partition by report_id), 0)
        as supplies_cost,
    fixed_expenses * hours / nullif(sum(hours) over (partition by report_id), 0) as fixed_cost
from bookings
