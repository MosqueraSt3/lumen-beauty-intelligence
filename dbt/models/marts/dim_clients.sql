-- One row per client who has booked, with their visit history and where they are in their refill cycle.
-- The cycle is the retouch interval the studio set in the booking app for the services of the client's last
-- visit in their main family (the shortest, if several). Without one, the family's cycle (int_family_cycles:
-- observed when there is enough data, otherwise the seed's assumption). Status follows the booking app's rule
-- on the snapshot date: due at the cycle, at risk and lapsed a fixed number of days later.
with bookings as (

    select * from {{ ref('int_bookings__enriched') }}

),

as_of as (

    select max(snapshot_on) as as_of_date from bookings

),

completed as (

    select * from bookings
    where is_completed

),

main_family_visits as (

    select
        client_key,
        service_family,
        family_label_es,
        count(*) as family_visits,
        max(booked_on) as last_family_visit_on
    from completed
    where service_family <> 'add_ons'
    group by client_key, service_family, family_label_es
    qualify row_number() over (
        partition by client_key
        order by count(*) desc, max(booked_on) desc
    ) = 1

),

last_family_visits as (

    -- The services of the last visit in each family
    select
        client_key,
        service_family,
        retouch_interval_days
    from completed
    where service_family <> 'add_ons'
    qualify booked_on = max(booked_on) over (partition by client_key, service_family)

),

last_family_visit_services as (

    -- The shortest retouch interval the studio set for those services
    select
        client_key,
        service_family,
        min(retouch_interval_days) as service_cycle_days
    from last_family_visits
    group by client_key, service_family

),

main_family as (

    select
        main_family_visits.*,
        case
            -- After a single visit, families with a first follow-up (micropigmentation touch-up) use it.
            when main_family_visits.family_visits = 1 and cycles.first_visit_cycle_days is not null
                then cycles.first_visit_cycle_days
            else coalesce(services.service_cycle_days, cycles.cycle_days_used)
        end as expected_cycle_days,
        case
            when main_family_visits.family_visits = 1 and cycles.first_visit_cycle_days is not null
                then 'first_visit'
            when services.service_cycle_days is not null then 'service'
            when cycles.is_cycle_observed then 'observed'
            else 'assumed'
        end as cycle_source
    from main_family_visits
    left join {{ ref('int_family_cycles') }} as cycles using (service_family)
    left join last_family_visit_services as services using (client_key, service_family)

),

history as (

    select
        client_key,
        min(booked_on) filter (where is_completed) as first_visit_on,
        max(booked_on) filter (where is_completed) as last_visit_on,
        count(*) filter (where is_completed) as completed_visits,
        count(*) filter (where status = 'cancelled') as cancelled_bookings,
        count(*) filter (where status = 'no_show') as no_shows,
        sum(revenue) as lifetime_revenue,
        bool_or(status in ('pending', 'confirmed') and booked_on >= (select as_of.as_of_date from as_of))
            as has_upcoming_booking,
        median(days_since_previous_family_visit) as median_days_between_visits
    from bookings
    group by client_key

)

select
    history.client_key,
    history.first_visit_on,
    history.last_visit_on,
    history.completed_visits,
    history.completed_visits >= 2 as is_returning,
    history.cancelled_bookings,
    history.no_shows,
    history.lifetime_revenue,
    history.median_days_between_visits,
    main_family.service_family as main_family,
    main_family.family_label_es as main_family_label_es,
    main_family.expected_cycle_days,
    main_family.cycle_source,
    main_family.last_family_visit_on,
    main_family.last_family_visit_on + to_days(main_family.expected_cycle_days) as next_visit_due_on,
    date_diff('day', main_family.last_family_visit_on, as_of.as_of_date) as days_since_last_family_visit,
    history.has_upcoming_booking,
    coalesce(clients.is_erased, false) as is_erased,
    case
        -- Her data was erased: her bookings still count, but she is never contacted again
        when clients.is_erased then 'erased'
        when history.completed_visits = 0 then 'never_completed'
        when history.has_upcoming_booking then 'booked'
        when main_family.service_family is null then 'add_ons_only'
        when
            date_diff('day', main_family.last_family_visit_on, as_of.as_of_date)
            < main_family.expected_cycle_days then 'active'
        when
            date_diff('day', main_family.last_family_visit_on, as_of.as_of_date)
            < main_family.expected_cycle_days + {{ var('at_risk_after_due_days') }} then 'due'
        when
            date_diff('day', main_family.last_family_visit_on, as_of.as_of_date)
            < main_family.expected_cycle_days + {{ var('lapsed_after_due_days') }} then 'at_risk'
        else 'lapsed'
    end as cycle_status,
    as_of.as_of_date
from history
cross join as_of
left join main_family using (client_key)
left join {{ ref('stg_bookings_db__clients') }} as clients using (client_key)
