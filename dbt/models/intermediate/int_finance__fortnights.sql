-- Each fortnight's numbers, computed as the booking app's finance screen does (FinanceService.calculateSummary):
-- income → minus non-partner commissions → minus fixed expenses = net, and the percentages applied to the net.
-- Only fortnights with registered income: browsing the app creates empty ones with carried-over expenses.
with incomes as (

    select
        incomes.report_id,
        incomes.staff_key,
        sum(incomes.amount) as income,
        -- The app rounds each staff member's commission
        round(sum(incomes.amount) * coalesce(any_value(staff.commission_pct), 0) / 100)
        * (not coalesce(any_value(staff.is_partner), false))::int as commission
    from {{ ref('stg_bookings_db__daily_incomes') }} as incomes
    left join {{ ref('stg_bookings_db__staff') }} as staff using (staff_key)
    group by incomes.report_id, incomes.staff_key

),

per_report as (

    select
        report_id,
        sum(income) as registered_income,
        sum(commission) as commissions
    from incomes
    group by report_id

),

expenses as (

    select
        report_id,
        sum(amount) as fixed_expenses
    from {{ ref('stg_bookings_db__report_expenses') }}
    group by report_id

),

totals as (

    select
        periods.*,
        per_report.registered_income,
        per_report.commissions,
        coalesce(expenses.fixed_expenses, 0) as fixed_expenses,
        per_report.registered_income - per_report.commissions - coalesce(expenses.fixed_expenses, 0) as net
    from {{ ref('stg_bookings_db__finance_periods') }} as periods
    inner join per_report using (report_id)
    left join expenses using (report_id)
    where per_report.registered_income > 0

)

select
    *,
    round(net * supplies_pct / 100) as supplies_allocation,
    round(net * savings_pct / 100) as savings,
    round(net * reinvestment_pct / 100) as reinvestment,
    round(net * greatest(0, 100 - savings_pct - reinvestment_pct - supplies_pct) / 100) as owner_share
from totals
