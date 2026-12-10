-- Headline numbers of the market, per segment, from the latest census.
select
    segment,
    count(*) filter (where is_operational) as operational_places,
    count(*) filter (where not is_operational) as closed_places,
    count(*) filter (where is_operational and offers_lashes) as offering_lashes,
    count(*) filter (where is_operational and offers_brows) as offering_brows,
    count(*) filter (where is_operational and offers_micropigmentation) as offering_micropigmentation,
    round(avg(rating) filter (where is_operational), 2) as avg_rating,
    median(review_count) filter (where is_operational) as median_review_count,
    round(avg(has_website::int) filter (where is_operational), 2) as share_with_website
from {{ ref('dim_competitors') }}
where not is_own_studio
group by segment
