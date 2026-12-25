-- Organisations the app can show. EU institutions are marked: for them "abroad" means little.
with every as (
  select b.buyer, any_value(b.buyer_name) as name, count(distinct b.as_written) as spellings,
    mode(n.country) as country, mode(s.town) as town,
    avg((b.type in ('5', '5A', 'eu-ins-bod-ag', 'eu-int-org', 'int-org'))::int) > 0.5 as eu_body
  from {{ ref('lead_buyers') }} b join {{ ref('stg_notices') }} n using (notice_id)
  join {{ ref('stg_buyers') }} s on s.notice_id = b.notice_id and s.name = b.as_written
  group by b.buyer)
select row_number() over (order by buyer)::int as id, * from every
where buyer in (select buyer from {{ ref('tenders') }} where day >= '{{ var("since") }}')
