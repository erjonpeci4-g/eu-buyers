"""How often is the matching right? python -m eubuyers.match.evaluate practice|test

Uses pairs labelled by reading (data/labelled_pairs.csv). The test pairs are scored once, after everything is fixed.
precision  of the pairs we joined, the share that really is the same organisation
recall     of the pairs that really are the same, the share we joined (among likely pairs; see `found` for the rest)
"""
import json
import sys

import numpy as np
import polars as pl

from ..paths import DATA, MATCH
from . import names


def simple(name):
    return ' '.join(name.lower().split())


def decisions(side, rows):
    """For each labelled pair: did we join it, and would two simple rules have joined it."""
    m = pl.read_parquet(MATCH / f'{side}.parquet').with_columns(
        t=pl.Series([names.town(x) for x in pl.read_parquet(MATCH / f'{side}.parquet')['town']]))
    m = m.sort('n', descending=True)
    want = set(rows['name_a']) | set(rows['name_b'])
    look = {}
    for c, name, t, nid, e in m.filter(pl.col('name').is_in(list(want))).select('country', 'name', 't', 'national_id', 'entity').iter_rows():
        num = names.number(nid, c)
        for key in ((c, name, t, num), (c, name, t, None), (c, name, None, num), (c, name, None, None)):
            look.setdefault(key, e)

    def find(c, name, t, num):
        t, num = t or '', num or ''
        for key in ((c, name, t, num), (c, name, None, num) if num else (c, name, t, None), (c, name, t, None), (c, name, None, None)):
            if key in look:
                return look[key]

    ours, exact, number = [], [], []
    for r in rows.iter_rows(named=True):
        a, b = (find(r['country'], r[f'name_{x}'], r[f'town_{x}'], r[f'num_{x}']) for x in 'ab')
        ours.append(None if a is None or b is None else a == b)
        exact.append(simple(r['name_a']) == simple(r['name_b']))
        number.append(exact[-1] or bool(r['num_a']) and r['num_a'] == r['num_b'])
    return ours, exact, number


def rates(said, truth, weight):
    said, truth, weight = np.array(said, bool), np.array(truth, bool), np.array(weight, float)
    hit = (weight * (said & truth)).sum()
    p, r = hit / max((weight * said).sum(), 1e-9), hit / max((weight * truth).sum(), 1e-9)
    return p, r, 2 * p * r / max(p + r, 1e-9)


def with_range(said, truth, weight, seed=8031):
    rng, n = np.random.default_rng(seed), len(truth)
    said, truth, weight = map(np.array, (said, truth, weight))
    boot = np.array([rates(said[i], truth[i], weight[i]) for i in rng.integers(0, n, (2000, n))])
    return {k: [round(float(x), 3) for x in (v, *np.percentile(boot[:, j], [2.5, 97.5]))]
            for j, (k, v) in enumerate(zip(('precision', 'recall', 'f1'), rates(said, truth, weight)))}


def run(which, log=print):
    d = pl.read_csv(DATA / 'labelled_pairs.csv', infer_schema_length=0).filter(pl.col('set') == which)
    out = {}
    for side in ('buyers', 'wins'):
        rows = d.filter(pl.col('side') == side)
        truth, weight = [x == '1' for x in rows['same']], [float(x) for x in rows['weight']]
        ours, exact, number = decisions(side, rows)
        lost = sum(x is None for x in ours)
        out[side] = {'pairs': len(rows), 'not_found': lost}
        for name, said in (('same spelling', exact), ('same spelling or number', number), ('ours', [bool(x) for x in ours])):
            out[side][name] = with_range(said, truth, weight)
            log(f'{side:7}{name:25}', {k: v for k, v in out[side][name].items()})
        out[side]['mistakes'] = [f"{'joined wrongly' if o else 'missed'}: {r['name_a']} [{r['town_a']}] / {r['name_b']} [{r['town_b']}]"
                                 for o, t, r in zip(ours, truth, rows.iter_rows(named=True)) if bool(o) != t]
    (DATA / f'matching_{which}.json').write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')
    return out


if __name__ == '__main__':
    r = run(sys.argv[1])
    if sys.argv[1] == 'practice':
        for s in ('buyers', 'wins'):
            print(*r[s]['mistakes'], sep='\n')
