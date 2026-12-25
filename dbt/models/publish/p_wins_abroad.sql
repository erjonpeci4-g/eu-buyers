-- The evidence: every contract won by a company from another country, with its source link.
select w.notice_id, b.id as buyer, w.day, left(w.cpv, 8)::int as cpv, t.title,
  w.company, w.company_name, w.country as company_country,
  case when w.size in ('micro', 'small', 'medium', 'sme') then 'small' when w.size = 'large' then 'large' end as size,
  case when w.value_check = 'ok' then round(w.eur)::bigint end as eur, w.value_check, coalesce(w.bids, t.bids)::float as bids, w.linked,
  'https://ted.europa.eu/en/notice/-/detail/' || w.notice_id as url
from {{ ref('win_values') }} w join {{ ref('tenders') }} t using (notice_id) join {{ ref('p_buyers') }} b on b.buyer = t.buyer
where w.country <> t.buyer_country and w.day >= '{{ var("since") }}' and regexp_matches(t.cpv, '^\d{8}')
order by b.id, w.day desc
