-- A buyer that typed only "." or "-" as its name cannot be identified (about 200 notices, most from one office in Vienna).
select * from {{ lake('clean/buyers/*.parquet') }} where regexp_matches(name, '[\p{L}\d]')
qualify row_number() over (partition by notice_id, pos order by name, country, town, national_id, type) = 1
