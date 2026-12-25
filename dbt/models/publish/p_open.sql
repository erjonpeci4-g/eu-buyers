-- Tenders that can still be answered, tied to the buyer's record where the buyer is known.
select o.notice_id, b.id as buyer, coalesce(b.name, o.buyer) as buyer_name, o.buyer_country as country, o.buyer_town as town, o.day,
  left(o.cpv, 8)::int as cpv, list_transform(list_filter(o.cpvs, lambda x: regexp_matches(x, '^\d{8}')), lambda x: left(x, 8)::int) as cpvs,
  o.title, o.headline, o.deadline, o.framework, o.languages, o.documents, o.snapshot,
  case when o.value between 500 and 5e9 and not coalesce(o.framework, false)
    then round(case when o.currency = 'EUR' then o.value else o.value / r.rate end)::bigint end as eur,
  'https://ted.europa.eu/en/notice/-/detail/' || o.notice_id as url
from {{ ref('stg_open') }} o
left join {{ ref('stg_match_buyers') }} m on m.country = coalesce(o.buyer_country, '??') and m.name = o.buyer
  and m.town = coalesce(o.buyer_town, '') and m.national_id = coalesce(o.buyer_national_id, '')
left join {{ ref('p_buyers') }} b on b.buyer = m.entity
left join {{ ref('daily_rates') }} r on r.currency = o.currency and r.day = o.day
where regexp_matches(o.cpv, '^\d{8}')
