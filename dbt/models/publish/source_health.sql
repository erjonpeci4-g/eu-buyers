-- How fresh and how complete each source is. Shown in the app under "About the data".
select 'Old format, TED CSV 2018-2023' as source, max(day)::varchar as newest, count(*) as notices,
  avg(awarded::int) as has_winner, (select avg((country is not null)::int) from {{ ref('stg_wins') }} where linked = 'given') as winner_country_known, 'data.europa.eu/data/datasets/ted-csv' as link
from {{ ref('stg_notices') }} where source = 'csv'
union all
select 'New format (eForms), TED search API', max(n.day)::varchar, count(distinct n.notice_id), count(distinct case when n.awarded then n.notice_id end)
  / count(distinct n.notice_id), avg((w.country is not null)::int), 'api.ted.europa.eu'
from {{ ref('stg_notices') }} n left join {{ ref('stg_wins') }} w using (notice_id) where n.source = 'eforms'
union all
select 'Open tenders, TED search API', max(snapshot)::varchar, count(*), null, null, 'api.ted.europa.eu' from {{ ref('stg_open') }}
union all
select 'Exchange rates, European Central Bank', max(day)::varchar, count(*), null, null, 'ecb.europa.eu' from {{ ref('stg_rates') }}
