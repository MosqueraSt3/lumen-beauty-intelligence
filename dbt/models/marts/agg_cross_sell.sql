-- For each pair of service families: of the clients who use one, how many have also used the other.
-- Shows which services to offer to which clients.
with client_families as (

    select distinct
        client_key,
        service_family
    from {{ ref('fct_bookings') }}
    where is_completed and service_family <> 'add_ons'

),

families as (

    select distinct service_family from client_families

),

pairs as (

    select
        base.service_family as base_family,
        other.service_family as other_family
    from families as base
    cross join families as other
    where base.service_family <> other.service_family

),

counted as (

    select
        pairs.base_family,
        pairs.other_family,
        count(distinct base_clients.client_key) as base_clients,
        count(distinct other_clients.client_key) as clients_with_other
    from pairs
    inner join client_families as base_clients
        on pairs.base_family = base_clients.service_family
    left join client_families as other_clients
        on
            base_clients.client_key = other_clients.client_key
            and pairs.other_family = other_clients.service_family
    group by pairs.base_family, pairs.other_family

)

select
    base_family,
    other_family,
    base_clients,
    clients_with_other,
    base_clients - clients_with_other as clients_without_other
from counted
