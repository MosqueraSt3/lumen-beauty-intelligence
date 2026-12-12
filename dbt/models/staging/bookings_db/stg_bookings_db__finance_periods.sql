-- One row per fortnight (quincena) of the booking app's finances, with its percentages (ADR 0008).
with reports as (

    {{ latest_snapshot(source('bookings_db', 'bookings_db__financial_reports')) }}

),

configs as (

    {{ latest_snapshot(source('bookings_db', 'bookings_db__report_configs')) }}

)

select
    reports.report_id,
    reports.year,
    reports.month,
    reports.period,
    make_date(reports.year, reports.month, case when reports.period = 1 then 1 else 16 end) as period_start,
    case
        when reports.period = 1 then make_date(reports.year, reports.month, 15)
        else last_day(make_date(reports.year, reports.month, 1))
    end as period_end,
    -- Defaults are the app's when a fortnight has no saved configuration
    coalesce(configs.savings_pct, 10) as savings_pct,
    coalesce(configs.reinvestment_pct, 10) as reinvestment_pct,
    coalesce(configs.supplies_pct, case when reports.period = 1 then 24 else 15 end) as supplies_pct,
    coalesce(configs.supplies_balance, 0) as supplies_balance,
    coalesce(configs.supplies_deductions, 0) as supplies_deductions
from reports
left join configs on reports.report_id = configs.report_id
