-- One row per day of 2026-2027 with weekday, part of the month and public holidays.
with days as (

    select cast(range as date) as calendar_date
    from range(date '2026-01-01', date '2028-01-01', interval 1 day)

)

select
    days.calendar_date,
    isodow(days.calendar_date) as iso_weekday,
    day(days.calendar_date) as day_of_month,
    date_trunc('month', days.calendar_date) as calendar_month,
    case
        when day(days.calendar_date) <= 5 then '01-05'
        when day(days.calendar_date) <= 14 then '06-14'
        when day(days.calendar_date) <= 20 then '15-20'
        else '21-31'
    end as month_part,
    holidays.holiday_name is not null as is_holiday,
    holidays.holiday_name
from days
left join {{ ref('co_holidays') }} as holidays on days.calendar_date = holidays.holiday_date
