select notice_id from {{ ref('p_open') }} where deadline < snapshot
