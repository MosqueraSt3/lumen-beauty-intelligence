-- Client satisfaction per service family, from the booking app's post-appointment survey. The response rate
-- counts completed bookings since the first surveyed one, so months before the survey existed do not dilute it.
with reviews as (

    select * from {{ ref('stg_bookings_db__reviews') }}
    where booking_id is not null

),

bookings as (

    select
        booking_id,
        service_family,
        family_label_es,
        booked_on,
        is_completed
    from {{ ref('int_bookings__enriched') }}

),

surveys_start as (

    select min(bookings.booked_on) as surveys_from
    from reviews
    inner join bookings using (booking_id)

),

surveyed_period as (

    select
        bookings.*,
        surveys_start.surveys_from
    from bookings
    inner join surveys_start on bookings.booked_on >= surveys_start.surveys_from
    where bookings.is_completed

)

select
    cast(surveyed_period.service_family as varchar) as service_family,
    cast(any_value(surveyed_period.family_label_es) as varchar) as family_label_es,
    cast(count(*) as bigint) as completed_bookings,
    cast(count(reviews.review_id) as bigint) as responses,
    cast(count(reviews.review_id) / count(*) as double) as response_rate,
    cast(avg(reviews.rating) as double) as avg_rating,
    cast(count(*) filter (where reviews.rating = 5) / nullif(count(reviews.review_id), 0) as double)
        as five_star_share,
    cast(count(*) filter (where reviews.rating <= 3) / nullif(count(reviews.review_id), 0) as double)
        as low_rating_share,
    cast(any_value(surveyed_period.surveys_from) as date) as surveys_from
from surveyed_period
left join reviews using (booking_id)
group by surveyed_period.service_family
