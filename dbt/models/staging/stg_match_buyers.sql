-- spelling -> organisation, written by eubuyers/match/build.py
select country, name, town, national_id, entity, entity_name from {{ lake('match/buyers.parquet') }}
