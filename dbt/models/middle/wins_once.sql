-- Each win with its company.
-- Old notices write Kosovo as 1A, but buyers in the UK and Estonia also used 1A for "other": Istanbul, Beijing, New York.
-- So 1A counts as Kosovo only when the town or the company name says so. Otherwise the country is unknown.
-- The same result published again (a correction) counts once: the newest stays.
with named as (
  select w.notice_id, case when w.country = 'XK' and n.source = 'csv' and not {{ in_kosovo('w.town', 'w.name') }} then null else w.country end as country, w.size, w.value, w.currency, w.bids, w.linked, n.day, n.cpv, n.framework, n.procedure_id,
    hash(n.procedure_id, m.entity, w.lots, w.value) as result,
    m.entity as company, m.entity_name as company_name
  from {{ ref('stg_wins') }} w
  join {{ ref('stg_notices') }} n using (notice_id)
  join {{ ref('stg_match_wins') }} m
    on m.country = coalesce(w.country, '??') and m.name = w.name and m.town = coalesce(w.town, '') and m.national_id = coalesce(w.national_id, '')
  where n.day >= '{{ var("since") }}'
)
select * exclude (result) from named
qualify procedure_id is null or row_number() over (partition by result order by day desc, notice_id desc, country, size, bids, currency, linked) = 1
