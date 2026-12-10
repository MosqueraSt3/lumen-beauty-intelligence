-- The 2027 campaign calendar: one row per commercial date and service family, with when to start the
-- campaign (family lead time) and what 2026 showed for that date, when it was inside the data.
with events as (

    select * from {{ ref('commercial_events') }}
    where year(event_date) = 2027

),

families as (

    select distinct
        service_family,
        family_label_es,
        campaign_lead_days
    from {{ ref('service_families') }}
    where campaign_lead_days is not null

),

uplift as (

    select * from {{ ref('agg_event_uplift') }}

)

select
    events.event_id || '__' || families.service_family as campaign_id,
    events.event_id,
    events.event_key,
    events.event_name_es,
    events.event_date,
    events.date_confidence,
    events.kind,
    families.service_family,
    families.family_label_es,
    families.campaign_lead_days,
    events.event_date - families.campaign_lead_days as campaign_start,
    events.event_date - 1 as campaign_end,
    events.message_es,
    uplift.uplift as uplift_2026,
    uplift.completed_bookings as bookings_before_2026
from events
inner join families
    on list_contains(string_split(events.families, '|'), families.service_family)
left join uplift on events.event_key = uplift.event_key
