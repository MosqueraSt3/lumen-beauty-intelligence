-- Revenue and activity per month and service family (completed bookings, plus no-show fines).
with bookings as (

    select * from {{ ref('fct_bookings') }}

),

first_visits as (

    select
        client_key,
        min(booked_month) as first_month
    from bookings
    where is_completed
    group by client_key

)

select
    bookings.booked_month,
    bookings.service_family,
    bookings.family_label_es,
    count(*) filter (where bookings.is_completed) as completed_bookings,
    count(*) filter (where bookings.status = 'cancelled') as cancelled_bookings,
    count(*) filter (where bookings.status = 'no_show') as no_shows,
    sum(bookings.revenue) as revenue,
    count(distinct bookings.client_key) filter (where bookings.is_completed) as clients,
    count(distinct bookings.client_key) filter (
        where bookings.is_completed and first_visits.first_month = bookings.booked_month
    ) as new_clients,
    round(avg(bookings.is_retouch::int) filter (where bookings.is_completed), 3) as retouch_share,
    round(avg(bookings.price_charged) filter (where bookings.is_completed), 0) as avg_ticket
from bookings
left join first_visits using (client_key)
group by all
