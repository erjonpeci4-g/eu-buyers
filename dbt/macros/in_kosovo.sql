{% macro in_kosovo(town, name) %}(regexp_matches(coalesce({{ town }}, ''), '(?i)pri(s|š)h?tin|prizren|ferizaj|uro(s|š)evac|gjilan|gnjilane|gjakov|(đ|dj)akovica|peja|pejë|mitrovic|podujev|fush|lipjan|vushtrri|suharek')
      or regexp_matches({{ name }}, '(?i)kosov|sh\.?p\.?k')){% endmacro %}
