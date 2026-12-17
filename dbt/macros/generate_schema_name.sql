{% macro generate_schema_name(custom_schema_name, node) -%}
    {#- Use the custom schema exactly as given (e.g. "warehouse") instead of
        dbt's default "<target schema>_<custom schema>". With no custom schema,
        fall back to the target schema ("staging"), so existing models and
        seeds stay where they are. -#}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
