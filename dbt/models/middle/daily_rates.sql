-- The last known exchange rate for every calendar day, so amounts can be joined on the day itself.
select d.day::date as day, r.currency, r.rate
from (select unnest(generate_series(date '2017-12-01', current_date, interval 1 day)) as day) d
cross join (select distinct currency from {{ ref('stg_rates') }}) c
asof join {{ ref('stg_rates') }} r on r.currency = c.currency and d.day >= r.day
where r.day > d.day - interval 30 day
