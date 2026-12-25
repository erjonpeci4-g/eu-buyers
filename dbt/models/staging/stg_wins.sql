{{ config(materialized='table') }}
-- One row per notice and winning company.
select w.* from {{ lake('clean/wins/*.parquet') }} w
qualify row_number() over (partition by notice_id, name order by value desc nulls last, country, town, national_id, size, bids, lots) = 1
