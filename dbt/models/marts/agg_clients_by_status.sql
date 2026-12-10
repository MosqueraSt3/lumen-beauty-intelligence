-- Clients per refill-cycle status and main service family: the client view without client-level rows.
select
    cycle_status,
    main_family,
    main_family_label_es,
    count(*) as clients,
    sum(lifetime_revenue) as lifetime_revenue,
    round(avg(lifetime_revenue), 0) as avg_lifetime_revenue,
    round(avg(completed_visits), 2) as avg_visits,
    any_value(as_of_date) as as_of_date
from {{ ref('dim_clients') }}
group by cycle_status, main_family, main_family_label_es
