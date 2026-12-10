-- One row per place returned by a search: the same place appears once per query, tile and run.
with pages as (

    select
        text_search.run_id,
        text_search.fetched_at,
        text_search.ingest_date,
        text_search.query,
        text_search.tile_id,
        text_search.page,
        text_search.is_offline_fixture,
        text_search.response
    from {{ source('google_places', 'google_places__text_search') }} as text_search

),

places as (

    select
        pages.run_id,
        pages.fetched_at,
        pages.ingest_date,
        pages.query,
        pages.tile_id,
        pages.page,
        pages.is_offline_fixture,
        unnest(cast(pages.response -> '$.places' as json[])) as place
    from pages

)

select
    place ->> '$.id' as place_id,
    place ->> '$.displayName.text' as place_name,
    place ->> '$.formattedAddress' as address,
    cast(place ->> '$.location.latitude' as double) as latitude,
    cast(place ->> '$.location.longitude' as double) as longitude,
    place ->> '$.primaryType' as primary_type,
    cast(place -> '$.types' as varchar[]) as place_types,
    place ->> '$.businessStatus' as business_status,
    cast(place ->> '$.rating' as decimal(2, 1)) as rating,
    coalesce(cast(place ->> '$.userRatingCount' as integer), 0) as review_count,
    place ->> '$.websiteUri' as website_url,
    place ->> '$.googleMapsUri' as google_maps_url,
    query as search_query,
    tile_id,
    page as result_page,
    run_id,
    fetched_at,
    ingest_date as observed_on,
    is_offline_fixture
from places
