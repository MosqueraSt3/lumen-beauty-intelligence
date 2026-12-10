{#- Render a Python/YAML list of strings as a DuckDB varchar[] literal, e.g. ['a', 'b']::varchar[]. -#}
{% macro varchar_list(values) -%}
    [{%- for v in values %}'{{ v | replace("'", "''") }}'{{ ', ' if not loop.last }}{% endfor -%}]::varchar[]
{%- endmacro %}
