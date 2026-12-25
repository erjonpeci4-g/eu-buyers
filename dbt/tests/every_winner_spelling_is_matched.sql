select (select count(*) from {{ ref('stg_wins') }}) as wins, count(*) as matched
from {{ ref('stg_wins') }} w semi join {{ ref('stg_match_wins') }} m
  on m.country = coalesce(w.country, '??') and m.name = w.name and m.town = coalesce(w.town, '') and m.national_id = coalesce(w.national_id, '')
having matched < 0.999 * wins
