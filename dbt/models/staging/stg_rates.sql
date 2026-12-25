-- European Central Bank reference rates: units of a currency for one euro, per day.
select day, currency, rate from {{ lake('clean/rates.parquet') }}
