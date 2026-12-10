with services as (

    {{ latest_snapshot(source('bookings_db', 'bookings_db__services')) }}

),

categories as (

    {{ latest_snapshot(source('bookings_db', 'bookings_db__service_categories')) }}

)

select
    services.service_id,
    services.service_name,
    categories.category_name,
    categories.slug as category_slug,
    services.duration_minutes,
    services.price as list_price,
    services.retouch_price as list_retouch_price,
    services.retouch_interval_days,
    services.requires_patch_test,
    services.is_active
from services
left join categories on services.category_id = categories.category_id
