-- Found by reading the source: most winners marked 1A (Kosovo) in old notices were from Turkey, India, China or the USA.
select w.notice_id, w.company_name from {{ ref('win_values') }} w join {{ ref('stg_notices') }} n using (notice_id)
join {{ ref('stg_wins') }} s on s.notice_id = w.notice_id and s.country = 'XK'
where w.country = 'XK' and n.source = 'csv' group by all having not bool_or({{ in_kosovo('s.town', 's.name') }})
