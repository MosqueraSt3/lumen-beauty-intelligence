{#- The studio's own Place IDs as a list, from var `own_place_ids` (a list or a comma-separated string). -#}
{% macro own_place_ids() -%}
    {%- set raw = var('own_place_ids') -%}
    {%- if raw is string -%}
        {%- set raw = raw.split(',') -%}
    {%- endif -%}
    {{- return(raw | map('trim') | reject('equalto', '') | list) -}}
{%- endmacro %}
