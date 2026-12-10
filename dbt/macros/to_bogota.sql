{#- The booking app stores UTC in `timestamp without time zone`; convert to local Bogota time. -#}
{% macro to_bogota(column) -%}
    timezone('America/Bogota', timezone('UTC', {{ column }}))
{%- endmacro %}
