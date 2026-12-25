-- The EU's own studies put direct awards abroad at a few percent. Far outside 1-10% in any year means a country was misread.
select year(day) as y, avg(abroad::int) as share from {{ ref('p_tenders') }} group by 1 having share not between 0.01 and 0.10
