-- One row per day, breakdown and value, from the latest run that read that day.
with latest_run as (

    select
        day,
        max(extracted_at) as extracted_at
    from {{ source('umami', 'umami__daily_metrics') }}
    group by day

)

select
    metrics.day,
    metrics.metric,
    coalesce(metrics.name, '(none)') as metric_value,
    sum(metrics.count) as total
from {{ source('umami', 'umami__daily_metrics') }} as metrics
inner join latest_run
    on metrics.day = latest_run.day and metrics.extracted_at = latest_run.extracted_at
group by metrics.day, metrics.metric, coalesce(metrics.name, '(none)')
