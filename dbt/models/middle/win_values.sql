-- Each win with its value in euros, and a plain reason when that value should not be believed.
with euros as (
  select o.*, case when o.currency = 'EUR' then value else value / r.rate end as eur
  from {{ ref('wins_once') }} o left join {{ ref('daily_rates') }} r on r.currency = o.currency and r.day = o.day
), usual as (  -- what a win normally costs in this line of business
  select left(cpv, 2) as division, median(eur) as mid from euros where eur > 500 and not coalesce(framework, false) group by 1
)
select e.*, case
    when eur is null then 'missing'
    when framework then 'framework ceiling'          -- a maximum for years, shared by all winners
    when eur < 500 then 'placeholder'                -- 0, 0.01 or 1 typed instead of a price
    when regexp_matches(regexp_replace(value::decimal(24,2)::varchar, '\.00$', ''), '^(9{6,}(\.99)?|1{6,}(\.11)?|123456\d*)$') then 'placeholder'
    when eur > 5e9 or eur > 2000 * mid and eur > 5e7 then 'too large'
    else 'ok' end as value_check
from euros e left join usual u on u.division = left(e.cpv, 2)
