-- One row per property, day, breakdown and value, from the newest run that read that property and day.
with latest_run as (

    select
        site,
        day,
        max(extracted_at) as extracted_at
    from {{ source('search_console', 'search_console__daily') }}
    group by site, day

)

select
    daily.site,
    case
        when daily.site like 'sc-domain:%' or daily.site like 'http%' then 'website'
        when daily.site like '%instagram.com%' then 'instagram'
        when daily.site like '%tiktok.com%' then 'tiktok'
        else 'other'
    end as property,
    daily.day,
    daily.dimension,
    coalesce(daily.value, '(total)') as dimension_value,
    daily.clicks,
    daily.impressions,
    daily.position as average_position
from {{ source('search_console', 'search_console__daily') }} as daily
inner join latest_run
    on
        daily.site = latest_run.site
        and daily.day = latest_run.day
        and daily.extracted_at = latest_run.extracted_at
