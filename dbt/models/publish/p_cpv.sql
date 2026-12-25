-- Official names of what can be bought, with how often it was bought.
with c as (select right(uri, 8) as code, label from {{ lake('clean/cpv.parquet') }}),
used as (select cpv, count(*) as tenders, sum(abroad::int) as abroad from {{ ref('p_tenders') }} group by 1)
select code, code::int as cpv, rtrim(code, '0') as stem, label, coalesce(tenders, 0) as tenders, coalesce(abroad, 0)::bigint as abroad
from c left join used on used.cpv = c.code::int where length(code) = 8
