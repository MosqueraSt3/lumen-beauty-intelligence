-- Which services a place offers (from keywords in its name) and how directly it competes with the studio.
-- Segments, strongest evidence first: a service keyword in the name, then showing up in several
-- service-specific searches, then Google's place types.
with places as (

    select
        latest.*,
        len(
            list_filter(
                latest.matched_queries,
                -- sqlfluff reads the lambda argument as an unqualified column
                lambda q: not list_contains({{ varchar_list(var('broad_queries')) }}, q)  -- noqa: RF03
            )
        ) as service_query_count
    from {{ ref('int_places__latest') }} as latest

),

keywords as (

    select
        service,
        lower(strip_accents(keyword)) as keyword
    from {{ ref('service_keywords') }}

),

services as (

    select
        places.place_id,
        bool_or(keywords.service = 'lashes') as offers_lashes,
        bool_or(keywords.service = 'brows') as offers_brows,
        bool_or(keywords.service = 'micropigmentation') as offers_micropigmentation
    from places
    inner join keywords
        on contains(lower(strip_accents(places.place_name)), keywords.keyword)
    group by places.place_id

)

select
    places.*,
    coalesce(services.offers_lashes, false) as offers_lashes,
    coalesce(services.offers_brows, false) as offers_brows,
    coalesce(services.offers_micropigmentation, false) as offers_micropigmentation,
    case
        when services.place_id is not null then 'specialist'
        when places.primary_type in ('hair_salon', 'hair_care', 'barber_shop') then 'hair_salon'
        when places.service_query_count >= {{ var('likely_specialist_min_service_queries') }}
            then 'likely_specialist'
        when list_has_any(places.place_types, ['beauty_salon', 'spa', 'nail_salon']) then 'beauty_generalist'
        else 'other'
    end as segment
from places
left join services using (place_id)
