-- Direct competitors (specialists and likely specialists) plus the studio itself, ranked by weighted
-- rating, with the distance to the studio. This is what the monthly competition report reads.
with places as (

    select * from {{ ref('dim_competitors') }}

),

studio as (

    select
        latitude,
        longitude
    from places
    where is_own_studio
    qualify row_number() over (order by place_id) = 1

),

direct as (

    select *
    from places
    where is_operational and (is_direct_competitor or is_own_studio)

)

select
    direct.place_id,
    direct.place_name,
    direct.segment,
    direct.is_own_studio,
    direct.rating,
    direct.review_count,
    direct.weighted_rating,
    direct.market_avg_rating,
    direct.rating_prior_reviews,
    rank() over (
        order by direct.weighted_rating desc nulls last, direct.review_count desc
    ) as weighted_rank,
    direct.has_website,
    direct.latitude,
    direct.longitude,
    direct.address,
    direct.google_maps_url,
    -- Haversine distance in km (Earth radius 6,371 km).
    round(
        2 * 6371 * asin(sqrt(
            pow(sin(radians(direct.latitude - studio.latitude) / 2), 2)
            + cos(radians(studio.latitude)) * cos(radians(direct.latitude))
            * pow(sin(radians(direct.longitude - studio.longitude) / 2), 2)
        )),
        2
    ) as distance_km_to_studio
from direct
left join studio on true
