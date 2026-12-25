"""The finding worth sharing, with the figures that could weaken it.  python -m eubuyers.check.finding -> data/finding.json"""
import json

import duckdb

from ..paths import DATA, WAREHOUSE

EU = "('AT','BE','BG','HR','CY','CZ','DK','EE','FI','FR','DE','GR','HU','IE','IT','LV','LT','LU','MT','NL','PL','PT','RO','SK','SI','ES','SE')"


def run():
    db = duckdb.connect(str(WAREHOUSE), read_only=True)
    one = lambda sql: db.execute(sql).fetchone()
    db.execute(f"""create temp table g as select t.buyer, any_value(b.country) country, count(*) n, sum(abroad::int) f from p_tenders t
        join p_buyers b on b.id = t.buyer where not eu_body and country in {EU} group by 1""")
    buyers, tenders, abroad, never = one('select count(*), sum(n), sum(f), sum((f = 0)::int) from g')
    half = one('select min(k) from (select row_number() over (order by f desc, buyer) k, sum(f) over (order by f desc, buyer) s from g) '
               'where s >= (select sum(f) / 2 from g)')[0]
    share = one(f'select sum(n) from (select n from g order by f desc, buyer limit {half})')[0] / tenders
    big, big_never = one('select count(*), sum((f = 0)::int) from g where n >= 100')
    out = dict(buyers=buyers, tenders=int(tenders), abroad=int(abroad), share_abroad=abroad / tenders, never=int(never), never_share=never / buyers,
               half_comes_from=half, half_share_of_buyers=half / buyers, those_buyers_share_of_all_tenders=float(share),
               buyers_with_100_tenders=big, of_those_never=int(big_never))
    (DATA / 'finding.json').write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == '__main__':
    print(run())
