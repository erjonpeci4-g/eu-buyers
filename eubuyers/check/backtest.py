"""Does a buyer's record tell you anything about what it does next?

python -m eubuyers.check.backtest
Buyers are ranked with awards up to 31 Dec 2025 only. Then we look at 2026, which the ranking never saw: of the tenders
the listed buyers awarded, how many went to a company from another country? EU institutions are left out.
The settings (how much a short record is pulled towards the average) are picked on 2025 with a ranking from 2020-2024.
"""
import json
import sys

import duckdb
import numpy as np

from ..paths import HERE, WAREHOUSE

LIST = 20      # buyers shown per line of business
NEED = 5       # tenders a buyer must have in it before it can be listed


def score(db, train, test, prior, how):
    """Share of the listed buyers' later tenders that went abroad, over all lines of business (CPV divisions)."""
    db.execute(f"""create or replace temp table h as
      with x as (select t.*, cpv // 1000000 as div, b.country from p_tenders t join p_buyers b on b.id = t.buyer where not b.eu_body),
      past as (select buyer, div, any_value(country) country, count(*) n, sum(abroad::int) f from x where day between {train} group by all),
      m as (select div, sum(f) / sum(n) as p from past group by 1),
      mc as (select div, country, (sum(f) + 20 * any_value(m.p)) / (sum(n) + 20) as p from past join m using (div) group by all),
      later as (select buyer, div, count(*) n2, sum(abroad::int) f2 from x where day between {test} group by all),
      s as (select past.*, coalesce(n2, 0) n2, coalesce(f2, 0) f2, {how.replace('PRIOR', str(prior))} as s
            from past join m using (div) join mc using (div, country) left join later using (buyer, div) where past.n >= {NEED})
      select *, row_number() over (partition by div order by s desc, n desc, buyer) as rk from s where n2 > 0""")
    return db.execute(f'select sum(f2), sum(n2), count(*), sum((f2 > 0)::int) from h where rk <= {LIST}').fetchone()


HOW = {
    'any buyer in the trade': 'hash(buyer)',
    'biggest buyers in the trade': 'n',
    'best country in the trade': 'mc.p',
    'raw share abroad': 'f / n',
    'our ranking': '(f + PRIOR * mc.p) / (n + PRIOR)',
}


def interval(db, seed=8031):
    """95% range by drawing the listed buyers again and again."""
    got = np.array(db.execute(f'select f2, n2 from h where rk <= {LIST}').fetchall(), float)
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(got), (2000, len(got)))
    r = got[pick, 0].sum(1) / got[pick, 1].sum(1)
    return [round(float(x), 4) for x in np.percentile(r, [2.5, 97.5])]


def run(log=print):
    db = duckdb.connect(str(WAREHOUSE), read_only=True)
    db.execute("set threads=4; set memory_limit='3GB'")
    a, b = "'2020-01-01' and '2024-12-31'", "'2025-01-01' and '2025-12-31'"
    tried = {k: score(db, a, b, k, HOW['our ranking']) for k in (1, 3, 5, 10, 20, 40)}
    prior = max(tried, key=lambda k: tried[k][0] / tried[k][1])
    log(f"settings tried on 2025: { {k: round(v[0] / v[1], 4) for k, v in tried.items()} } -> {prior}")
    a, b = "'2020-01-01' and '2025-12-31'", "'2026-01-01' and '2026-12-31'"
    every = db.execute(f"""select sum(abroad::int), count(*) from p_tenders t join p_buyers b on b.id = t.buyer
        where not eu_body and day between {b}""").fetchone()
    out = {'prior': prior, 'all_2026_tenders': {'abroad': every[0], 'tenders': every[1], 'share': every[0] / every[1]}}
    for name, how in HOW.items():
        f, n, k, some = score(db, a, b, prior, how)
        out[name] = {'buyers': k, 'bought_abroad_again': int(some), 'abroad': int(f), 'tenders': int(n), 'share': round(f / n, 4), 'range': interval(db)}
        log(f'{name:32} {k:5} buyers {n:7} tenders in 2026, abroad {f:6}  {f / n:.1%}  {out[name]["range"]}  {some} buyers bought abroad')
    (HERE / 'data' / 'backtest.json').write_text(json.dumps(out, indent=1, default=float))
    return out


if __name__ == '__main__':
    run()
