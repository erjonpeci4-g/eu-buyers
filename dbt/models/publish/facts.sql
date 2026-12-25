-- The totals quoted in the app and the README, computed here and nowhere else.
select (select count(*) from {{ ref('stg_notices') }}) as notices_all_years,
  (select count(*) from {{ ref('p_tenders') }}) as tenders, (select sum(abroad::int) from {{ ref('p_tenders') }}) as tenders_abroad,
  (select count(*) from {{ ref('p_buyers') }}) as buyers, (select count(distinct buyer) from {{ ref('p_tenders') }} where abroad) as buyers_abroad,
  (select count(*) from {{ ref('p_wins_abroad') }}) as wins_abroad, (select count(*) from {{ ref('p_open') }}) as open_tenders,
  (select min(day) from {{ ref('p_tenders') }}) as first_day, (select max(day) from {{ ref('p_tenders') }}) as last_day,
  (select max(snapshot) from {{ ref('stg_open') }}) as open_as_of,
  (select count(*) from {{ ref('win_values') }}) as wins, (select count(*) from {{ ref('win_values') }} where value_check = 'ok') as wins_value_ok,
  (select count(*) from {{ ref('win_values') }} where value_check = 'framework ceiling') as wins_framework,
  (select count(*) from {{ ref('win_values') }} where value_check = 'placeholder') as wins_placeholder,
  (select count(*) from {{ ref('win_values') }} where value_check = 'too large') as wins_too_large
