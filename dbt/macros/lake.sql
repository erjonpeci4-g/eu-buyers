{% macro lake(path) %}read_parquet('{{ var("lake") }}/{{ path }}', union_by_name = true){% endmacro %}
