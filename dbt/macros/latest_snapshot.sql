{#- Rows of the most recent full snapshot of a source table (run ids sort by time). -#}
{% macro latest_snapshot(source_relation) -%}
    select *
    from {{ source_relation }}
    where run_id = (select max(run_id) from {{ source_relation }})
{%- endmacro %}
