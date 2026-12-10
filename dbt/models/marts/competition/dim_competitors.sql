-- One row per business found by the census, ready for maps, rankings and the dashboard.
with places as (

    select * from {{ ref('int_places__classified') }}

),

market as (

    -- Market average rating, used as the prior of the Bayesian average below.
    select avg(rating) as avg_rating
    from places
    where business_status = 'OPERATIONAL' and segment = 'specialist' and rating is not null

)

select
    places.place_id,
    places.place_name,
    places.address,
    places.latitude,
    places.longitude,
    places.primary_type,
    places.segment,
    places.segment in ('specialist', 'likely_specialist') as is_direct_competitor,
    places.offers_lashes,
    places.offers_brows,
    places.offers_micropigmentation,
    places.business_status,
    places.business_status = 'OPERATIONAL' as is_operational,
    list_contains({{ varchar_list(own_place_ids()) }}, places.place_id) as is_own_studio,
    places.rating,
    places.review_count,
    case
        when places.rating is null then 'no reviews'
        when places.rating < 4.0 then 'under 4.0'
        when places.rating < 4.5 then '4.0 to 4.4'
        when places.rating < 4.8 then '4.5 to 4.7'
        else '4.8 to 5.0'
    end as rating_band,
    -- Bayesian average: a 5.0 with 2 reviews should not outrank a 4.8 with 200.
    round(
        (places.review_count * places.rating + {{ var('rating_prior_reviews') }} * market.avg_rating)
        / (places.review_count + {{ var('rating_prior_reviews') }}),
        2
    ) as weighted_rating,
    round(market.avg_rating, 4) as market_avg_rating,
    {{ var('rating_prior_reviews') }} as rating_prior_reviews,
    places.website_url is not null as has_website,
    places.website_url,
    places.google_maps_url,
    places.matched_queries,
    places.first_seen_on,
    places.last_seen_on,
    places.runs_seen,
    places.is_offline_fixture
from places
cross join market
