-- No price above 5 billion euros, and no 9,999,999, may reach the app. (Real case: a Dutch town, 9,999,999,999,999 for an accountant.)
select notice_id, eur from {{ ref('p_wins_abroad') }} where eur > 5e9 or eur = 9999999
