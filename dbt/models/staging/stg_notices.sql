{{ config(materialized='table') }}
-- Every award notice, old CSV format and eForms together. The same number in both sources is kept once, eForms first.
select * from {{ lake('clean/notices/*.parquet') }}
qualify row_number() over (partition by notice_id order by source = 'eforms' desc) = 1
