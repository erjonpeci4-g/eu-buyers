-- One row per awarded tender: who bought, and whether anyone from abroad or any small company won.
select w.notice_id, any_value(b.buyer) as buyer, any_value(w.day) as day, any_value(n.source) as source,
  any_value(n.country) as buyer_country, any_value(n.cpv) as cpv, any_value(n.kind) as kind, any_value(n.title) as title,
  any_value(n.framework) as framework, count(*) as winners, count(w.country) as winners_known,
  count(*) filter (w.country <> n.country) as foreign_winners,
  count(*) filter (w.country <> n.country and w.size in ('micro', 'small', 'medium', 'sme')) as foreign_small,
  count(*) filter (w.size in ('micro', 'small', 'medium', 'sme')) as small_winners, count(w.size) as sizes_known,
  any_value(n.bids) as bids, median(w.eur) filter (w.value_check = 'ok') as eur_per_winner
from {{ ref('win_values') }} w
join {{ ref('stg_notices') }} n using (notice_id)
join {{ ref('lead_buyers') }} b using (notice_id)
where n.country is not null
group by w.notice_id
