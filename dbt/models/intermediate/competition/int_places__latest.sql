-- One row per place: its most recent observation, plus history across runs.
with observations as (

    select * from {{ ref('stg_google_places__place_observations') }}

),

history as (

    select
        place_id,
        min(observed_on) as first_seen_on,
        max(observed_on) as last_seen_on,
        count(distinct run_id) as runs_seen,
        list(distinct search_query order by search_query) as matched_queries
    from observations
    group by place_id

),

latest as (

    select
        place_id,
        place_name,
        address,
        latitude,
        longitude,
        primary_type,
        place_types,
        business_status,
        rating,
        review_count,
        website_url,
        google_maps_url,
        run_id,
        fetched_at,
        observed_on,
        is_offline_fixture
    from observations
    qualify row_number() over (
        partition by place_id
        order by fetched_at desc, search_query asc, tile_id asc
    ) = 1

)

select
    latest.*,
    history.first_seen_on,
    history.last_seen_on,
    history.runs_seen,
    history.matched_queries
from latest
inner join history using (place_id)
