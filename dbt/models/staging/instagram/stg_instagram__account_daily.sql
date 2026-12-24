-- One row per account, Bogotá day and metric, from the newest run that read that day.
with latest_run as (

    select
        account_id,
        day,
        max(extracted_at) as extracted_at
    from {{ source('instagram', 'instagram__account_daily') }}
    group by account_id, day

)

select
    daily.account_id,
    daily.day,
    daily.metric,
    daily.value
from {{ source('instagram', 'instagram__account_daily') }} as daily
inner join latest_run
    on
        daily.account_id = latest_run.account_id
        and daily.day = latest_run.day
        and daily.extracted_at = latest_run.extracted_at
