-- Each month since 2020 must hold a normal amount of award notices: at least 40% of the middle month. A month with none counts as 0.
with n as (select date_trunc('month', day)::date as month, count(*) as n from {{ ref('stg_notices') }} where awarded group by 1),
m as (select x.month::date as month, coalesce(n.n, 0) as n
  from (select unnest(generate_series(date '2020-01-01', (select max(month) from n) - interval 1 month, interval 1 month)) as month) x
  left join n on n.month = x.month::date)
select * from m where n < 0.4 * (select median(n) from m where n > 0)
