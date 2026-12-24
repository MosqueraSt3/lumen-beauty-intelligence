-- Followers per age range, gender, city and country, from the newest run.
with latest_run as (

    select max(extracted_at) as extracted_at
    from {{ source('instagram', 'instagram__follower_demographics') }}

)

select
    demographics.account_id,
    demographics.breakdown,
    demographics.segment,
    demographics.followers
from {{ source('instagram', 'instagram__follower_demographics') }} as demographics
inner join latest_run on demographics.extracted_at = latest_run.extracted_at
