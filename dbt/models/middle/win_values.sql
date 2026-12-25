-- Each win with its company, its value in euros, and a plain reason when that value should not be believed.
with named as (
  select w.*, n.day, n.country as buyer_country, n.cpv, n.framework, n.procedure_id, n.source,
    m.entity as company, m.entity_name as company_name
  from {{ ref('stg_wins') }} w
  join {{ ref('stg_notices') }} n using (notice_id)
  join {{ ref('stg_match_wins') }} m
    on m.country = coalesce(w.country, '??') and m.name = w.name and m.town = coalesce(w.town, '') and m.national_id = coalesce(w.national_id, '')
), once as (  -- the same result published again (a correction) counts once: the newest stays
  select * from named
  qualify procedure_id is null or row_number() over (
    partition by procedure_id, company, lots::varchar, value order by day desc, notice_id desc) = 1
), euros as (
  select o.*, case when o.currency = 'EUR' then value else value / r.rate end as eur
  from once o asof left join {{ ref('stg_rates') }} r on o.currency = r.currency and o.day >= r.day
), usual as (  -- what a win normally costs in this line of business
  select left(cpv, 2) as division, median(eur) as mid from euros where eur > 500 and not coalesce(framework, false) group by 1
)
select e.*, case
    when eur is null then 'missing'
    when framework then 'framework ceiling'          -- a maximum for years, shared by all winners
    when eur < 500 then 'placeholder'                -- 0, 0.01 or 1 typed instead of a price
    when regexp_matches(replace(value::decimal(24,2)::varchar, '.', ''), '^(9{7,}|1{7,}|123456\d*)$') then 'placeholder'
    when eur > 5e9 or eur > 2000 * mid and eur > 5e7 then 'too large'
    else 'ok' end as value_check
from euros e left join usual u on u.division = left(e.cpv, 2)
