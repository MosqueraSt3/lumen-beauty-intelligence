-- One row per day: the latest reading of that day (a later run may complete an earlier one).
with ranked as (

    select
        *,
        row_number() over (partition by day order by extracted_at desc, run_id desc) as reading
    from {{ source('umami', 'umami__daily_stats') }}

)

select
    day,
    pageviews,
    visitors,
    visits,
    bounces,
    totaltime as total_seconds
from ranked
where reading = 1
