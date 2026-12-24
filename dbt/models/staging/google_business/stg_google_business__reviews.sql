-- Every review as seen in the newest run: stars and dates only. A review deleted on Google drops out.
with latest_run as (

    select max(extracted_at) as extracted_at
    from {{ source('google_business', 'google_business__reviews') }}

)

select
    reviews.location,
    reviews.review_id,
    reviews.stars,
    reviews.created_at,
    cast(timezone('America/Bogota', reviews.created_at) as date) as created_day,
    reviews.updated_at
from {{ source('google_business', 'google_business__reviews') }} as reviews
inner join latest_run on reviews.extracted_at = latest_run.extracted_at
