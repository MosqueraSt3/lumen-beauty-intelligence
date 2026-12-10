-- Does demand change with the part of the month (paydays fall on the 15th and the 30th)?
-- Open days only: Sundays and public holidays are excluded.
with days as (

    select * from {{ ref('int_daily_activity') }}
    where iso_weekday <> 7 and not is_holiday

),

overall as (

    select avg(completed_bookings) as avg_bookings from days

)

select
    days.month_part,
    count(*) as open_days,
    sum(days.completed_bookings) as completed_bookings,
    round(avg(days.completed_bookings), 2) as bookings_per_day,
    round(avg(days.revenue), 0) as revenue_per_day,
    round(avg(days.completed_bookings) / nullif(any_value(overall.avg_bookings), 0), 2) as index_vs_average
from days
cross join overall
group by days.month_part
