-- One row per location, day and metric, from the newest run that read that location and day.
with latest_run as (

    select
        location,
        day,
        max(extracted_at) as extracted_at
    from {{ source('google_business', 'google_business__daily_metrics') }}
    group by location, day

)

select
    metrics.location,
    metrics.day,
    lower(metrics.metric) as metric,
    case
        when metrics.metric like 'BUSINESS_IMPRESSIONS_%' then 'views'
        else 'actions'
    end as metric_group,
    metrics.value
from {{ source('google_business', 'google_business__daily_metrics') }} as metrics
inner join latest_run
    on
        metrics.location = latest_run.location
        and metrics.day = latest_run.day
        and metrics.extracted_at = latest_run.extracted_at
