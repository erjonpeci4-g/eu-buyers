select country, name, town, national_id, entity, entity_name from {{ lake('match/wins.parquet') }}
