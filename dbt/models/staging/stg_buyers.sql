select * from {{ lake('clean/buyers/*.parquet') }}
qualify row_number() over (partition by notice_id, pos order by name) = 1
