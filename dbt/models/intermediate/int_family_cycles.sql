-- Refill cycle per service family: the seed's assumption, what clients actually do, and the cycle used.
with families as (

    select
        service_family,
        any_value(family_label_es) as family_label_es,
        any_value(expected_cycle_days) as expected_cycle_days,
        any_value(first_visit_cycle_days) as first_visit_cycle_days
    from {{ ref('service_families') }}
    where service_family <> 'add_ons'
    group by service_family

),

returns as (

    -- Gaps between consecutive visits of the same family, after the first-visit follow-up when the
    -- family has one (those gaps follow first_visit_cycle_days, not the regular cycle).
    select
        enriched.service_family,
        enriched.days_since_previous_family_visit as gap_days
    from {{ ref('int_bookings__enriched') }} as enriched
    inner join families using (service_family)
    where
        enriched.is_completed
        and enriched.days_since_previous_family_visit is not null
        and (families.first_visit_cycle_days is null or enriched.family_visit_number > 2)

)

select
    families.service_family,
    families.family_label_es,
    families.expected_cycle_days,
    families.first_visit_cycle_days,
    count(returns.gap_days) as observed_returns,
    median(returns.gap_days) as observed_median_cycle_days,
    quantile_cont(returns.gap_days, 0.25) as observed_p25_cycle_days,
    quantile_cont(returns.gap_days, 0.75) as observed_p75_cycle_days,
    case
        when count(returns.gap_days) >= {{ var('min_returns_for_observed_cycle') }}
            then round(median(returns.gap_days))::integer
        else families.expected_cycle_days
    end as cycle_days_used,
    count(returns.gap_days) >= {{ var('min_returns_for_observed_cycle') }} as is_cycle_observed
from families
left join returns using (service_family)
group by
    families.service_family,
    families.family_label_es,
    families.expected_cycle_days,
    families.first_visit_cycle_days
