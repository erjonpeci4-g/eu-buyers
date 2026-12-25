-- The record the app counts from: awarded tenders where the winner's country is known.
select t.notice_id, b.id as buyer, t.day, left(t.cpv, 8)::int as cpv, t.foreign_winners > 0 as abroad,
  t.foreign_small > 0 as abroad_small, case when t.sizes_known > 0 then t.small_winners > 0 end as small,
  t.bids::float as bids, round(t.eur_per_winner)::bigint as eur
from {{ ref('tenders') }} t join {{ ref('p_buyers') }} b on b.buyer = t.buyer
where t.day >= '{{ var("since") }}' and t.winners_known > 0 and regexp_matches(t.cpv, '^\d{8}')
order by b.id, t.day
