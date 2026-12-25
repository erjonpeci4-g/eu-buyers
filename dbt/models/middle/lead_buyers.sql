-- The organisation behind each notice: the first buyer named in it, after matching spellings.
select b.notice_id, m.entity as buyer, m.entity_name as buyer_name, b.name as as_written, b.type
from {{ ref('stg_buyers') }} b
join {{ ref('stg_match_buyers') }} m
  on m.country = coalesce(b.country, '??') and m.name = b.name and m.town = coalesce(b.town, '') and m.national_id = coalesce(b.national_id, '')
qualify row_number() over (partition by b.notice_id order by b.pos) = 1
