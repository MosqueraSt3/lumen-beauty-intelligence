-- Followers, accounts followed and posts as seen by each run: one row per run day (the last run of the day).
with ranked as (

    select
        account_id,
        username,
        followers,
        follows,
        posts,
        extracted_at,
        cast(timezone('America/Bogota', extracted_at) as date) as snapshot_day,
        row_number() over (
            partition by account_id, cast(timezone('America/Bogota', extracted_at) as date)
            order by extracted_at desc
        ) as rank_in_day
    from {{ source('instagram', 'instagram__profile') }}

)

select
    account_id,
    snapshot_day,
    username,
    followers,
    follows,
    posts
from ranked
where rank_in_day = 1
