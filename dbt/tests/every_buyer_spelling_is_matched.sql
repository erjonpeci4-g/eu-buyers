-- If the matching step ran on older data than the cleaning step, notices would silently lose their buyer.
select count(*) as lost from {{ ref('stg_notices') }} n where n.awarded and n.source = 'eforms'
  and exists (select 1 from {{ ref('stg_buyers') }} b where b.notice_id = n.notice_id)
  and not exists (select 1 from {{ ref('lead_buyers') }} l where l.notice_id = n.notice_id)
having count(*) > 0
