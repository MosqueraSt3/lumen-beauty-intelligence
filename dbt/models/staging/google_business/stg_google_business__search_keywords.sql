-- One row per location, month and search term, from the newest run that read that location and month.
with latest_run as (

    select
        location,
        month,
        max(extracted_at) as extracted_at
    from {{ source('google_business', 'google_business__search_keywords') }}
    group by location, month

)

select
    keywords.location,
    keywords.month,
    lower(trim(keywords.keyword)) as keyword,
    keywords.impressions,
    keywords.below_threshold
from {{ source('google_business', 'google_business__search_keywords') }} as keywords
inner join latest_run
    on
        keywords.location = latest_run.location
        and keywords.month = latest_run.month
        and keywords.extracted_at = latest_run.extracted_at
