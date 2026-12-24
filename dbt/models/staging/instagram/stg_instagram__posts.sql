-- Every post, reel and story with its lifetime counts as of the newest run that saw it. Stories live 24 hours,
-- so a story keeps the counts of the last run that caught it.
with latest_run as (

    select
        media_id,
        max(extracted_at) as extracted_at
    from {{ source('instagram', 'instagram__posts') }}
    group by media_id

)

select
    posts.account_id,
    posts.media_id,
    lower(posts.media_type) as media_type,
    lower(posts.product_type) as product_type,
    posts.posted_at,
    cast(timezone('America/Bogota', posts.posted_at) as date) as posted_day,
    posts.permalink,
    posts.reach,
    posts.views,
    posts.likes,
    posts.comments,
    posts.saved,
    posts.shares,
    posts.total_interactions,
    posts.replies
from {{ source('instagram', 'instagram__posts') }} as posts
inner join latest_run
    on
        posts.media_id = latest_run.media_id
        and posts.extracted_at = latest_run.extracted_at
