select * from {{ lake('clean/open/*.parquet') }}
