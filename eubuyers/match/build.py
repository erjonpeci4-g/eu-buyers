"""Finds the same buyer, and the same winner, behind different spellings.

python -m eubuyers.match.build [buyers|wins]

1. profiles   every distinct (country, core name, company number or town), with how often it appears
2. pairs      likely matches: same core name, same company number, or close by letter triples (top 8 per name)
3. train      pairs where BOTH sides carry a valid company number teach the model. The number gives the answer and is
              hidden from the model, so it learns from names, towns and forms only and works where numbers are missing
4. join       same name in the same town first, then strongest pairs. Otherwise two groups with different company numbers
              of the same kind never join: a different number for the same name in the same town is a typing error or a
              second register, for another name it is another company
Result: lake/match/<side>.parquet, one row per (country, name, town, number) -> entity.
"""
import concurrent.futures as cf
import sys
import time

import duckdb
import numpy as np
import polars as pl
from rapidfuzz import distance, fuzz, process
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sparse_dot_topn import sp_matmul_topn

from ..paths import CLEAN, MATCH
from . import names

TOP, FLOOR = 8, 0.55       # neighbours per name, lowest letter similarity looked at
FEATURES = ['same_core', 'ratio', 'sort', 'set', 'partial', 'jaro', 'rare_shared', 'rare_left', 'numbers_differ',
            'form_same', 'form_clash', 'town_same', 'town_ratio', 'town_missing', 'town_in_name', 'len_min', 'len_gap', 'buyer']


def spellings(side):
    db = duckdb.connect()
    db.execute("set threads=4; set memory_limit='3GB'")
    src = f"select country, name, town, national_id from read_parquet('{(CLEAN / side).as_posix()}/*.parquet', union_by_name=true)"
    if side == 'buyers' and (CLEAN / 'open/latest.parquet').exists():  # buyers of open tenders are matched with the rest
        src += f" union all select buyer_country, buyer, buyer_town, buyer_national_id from '{(CLEAN / 'open/latest.parquet').as_posix()}'"
    df = pl.from_arrow(db.sql(f"""select coalesce(country, '??') country, name, coalesce(town, '') town, coalesce(national_id, '') national_id,
        count(*) n from ({src}) where name is not null group by all order by all""").to_arrow_table())
    every = df['name'].unique().to_list()
    with cf.ProcessPoolExecutor(4) as pool:
        split = dict(zip(every, pool.map(names.split_name, every, chunksize=5000)))
    towns = {x: names.town(x) for x in df['town'].unique()}
    return df.with_columns(
        core=pl.Series([split[x][0] for x in df['name']]), form=pl.Series([split[x][1] for x in df['name']]),
        t=pl.Series([towns[x] for x in df['town']]),
        num=pl.Series([names.number(i, c) for i, c in zip(df['national_id'], df['country'])])).filter(pl.col('core') != '')


def drop_junk_numbers(df):
    """A number is trusted only if it has a usual length for its country and does not sit on unrelated names."""
    df = df.with_columns(ln=pl.col('num').str.len_chars())
    shape = df.filter(pl.col('ln') > 0).group_by('country', 'ln').agg(k=pl.col('n').sum())
    shape = shape.with_columns(share=pl.col('k') / pl.col('k').sum().over('country')).filter(pl.col('share') >= 0.03)
    df = df.join(shape.select('country', 'ln', ok=pl.lit(True)), on=['country', 'ln'], how='left')
    df = df.with_columns(num=pl.when(pl.col('ok')).then('num').otherwise(pl.lit('')))
    many = df.filter(pl.col('num') != '').group_by('country', 'num').agg(cores=pl.col('core').n_unique())
    df = df.join(many, on=['country', 'num'], how='left').with_columns(shared=pl.col('cores').fill_null(0) > 12)
    return df.drop('ok', 'ln', 'cores')


def make_profiles(df):
    """One profile per (country, core, trusted number), or per (country, core, town) when there is no number."""
    key = pl.when((pl.col('num') != '') & ~pl.col('shared')).then(pl.lit('#') + pl.col('num')).otherwise(pl.col('t'))
    df = df.with_columns(k=key)
    p = (df.sort('n', descending=True).group_by('country', 'core', 'k', maintain_order=True)
         .agg(name=pl.col('name').first(), form=pl.col('form').filter(pl.col('form') != '').first(), t=pl.col('t').first(),
              num=pl.col('num').first(), shared=pl.col('shared').first(), n=pl.col('n').sum())
         .with_columns(pl.col('form').fill_null('')).sort('country', 'core', 'k').with_row_index('p'))
    return df.join(p.select('country', 'core', 'k', 'p'), on=['country', 'core', 'k']), p


def candidate_pairs(p):
    """Pairs of profile numbers (a < b)."""
    out = []
    for keys in (['country', 'core'], ['country', 'num']):  # same core name, or same number: link each to the largest
        g = p.filter(pl.col('num') != '') if 'num' in keys else p
        g = g.sort('n', descending=True).with_columns(top=pl.col('p').first().over(keys), rk=pl.col('p').cum_count().over(keys))
        out.append(g.filter(pl.col('rk') > 1).select(a='top', b='p'))
        prev = g.with_columns(prev=pl.col('p').shift(1).over(keys)).filter(pl.col('rk') > 2)
        out.append(prev.select(a='prev', b='p'))
    town = p.filter(pl.col('t') != '').sort('n', descending=True)  # same core and town
    out.append(town.with_columns(top=pl.col('p').first().over('country', 'core', 't')).filter(pl.col('top') != pl.col('p'))
               .select(a='top', b='p'))
    cores = (p.sort('n', descending=True).group_by('country', 'core', maintain_order=True)
             .agg(ps=pl.col('p').head(4), t=pl.col('t').head(4)))
    for (country,), g in cores.group_by('country', maintain_order=True):
        if len(g) < 2:
            continue
        v = TfidfVectorizer(analyzer='char_wb', ngram_range=(3, 3), dtype=np.float32, sublinear_tf=True,
                            max_df=max(2, int(0.02 * len(g))) if len(g) > 2000 else 1.0)
        try:
            m = v.fit_transform(g['core'].to_list())
        except ValueError:
            continue
        s = sp_matmul_topn(m, m.T.tocsr(), top_n=TOP + 1, threshold=FLOOR, sort=True, n_threads=4).tocoo()
        keep = s.row < s.col
        ps, ts = g['ps'].to_list(), g['t'].to_list()
        a, b = [], []
        for i, j in zip(s.row[keep].tolist(), s.col[keep].tolist()):
            a.append(ps[i][0]); b.append(ps[j][0])
            for x, tx in zip(ps[i], ts[i]):  # and the profiles of both names that share a town
                if tx and tx in ts[j]:
                    y = ps[j][ts[j].index(tx)]
                    if (x, y) != (ps[i][0], ps[j][0]):
                        a.append(x); b.append(y)
        out.append(pl.DataFrame({'a': a, 'b': b}, schema={'a': pl.UInt32, 'b': pl.UInt32}))
    x = pl.concat([o.with_columns(pl.all().cast(pl.UInt32)) for o in out])
    return (x.select(a=pl.min_horizontal('a', 'b'), b=pl.max_horizontal('a', 'b')).filter(pl.col('a') != pl.col('b')).unique()
            .sort('a', 'b'))


def features(p, pairs, side):
    """What the model sees. The company number is NOT here."""
    a, b = pairs['a'].to_numpy(), pairs['b'].to_numpy()
    core, form, town = p['core'].to_numpy(), p['form'].to_numpy(), p['t'].to_numpy()
    country = p['country'].to_numpy()
    A, B, TA, TB = core[a], core[b], town[a], town[b]
    cp = lambda f, x, y: process.cpdist(x, y, scorer=f, workers=4, dtype=np.float32)
    # how rare each word is in its country: sharing "Siemens" says a lot, sharing "Services" does not
    w = (pl.DataFrame({'c': country, 'w': core}).with_columns(pl.col('w').str.split(' ')).explode('w')
         .group_by('c', 'w').len().with_columns(idf=(pl.col('len').sum().over('c') / pl.col('len')).log()))
    idf = {(c, x): v for c, x, v in zip(w['c'], w['w'], w['idf'])}
    shared, left, digits = np.zeros(len(a), np.float32), np.zeros(len(a), np.float32), np.zeros(len(a), np.float32)
    sets = [set(x.split()) for x in core]
    for i, (x, y) in enumerate(zip(a.tolist(), b.tolist())):
        sx, sy, c = sets[x], sets[y], country[x]
        if sx == sy:
            shared[i] = max((idf[c, q] for q in sx), default=0)
            continue
        shared[i] = max((idf[c, q] for q in sx & sy), default=0)
        diff = sx ^ sy
        left[i] = max(idf[c, q] for q in diff)
        digits[i] = any(q.isdigit() for q in sx - sy) + any(q.isdigit() for q in sy - sx)
    la, lb = np.array([len(x) for x in A]), np.array([len(x) for x in B])
    fa, fb = form[a], form[b]
    miss = (TA == '') | (TB == '')
    inname = np.array([bool(s and s in y or t and t in x) for x, y, s, t in zip(A, B, TA, TB)])
    nospace = np.array([x.replace(' ', '') == y.replace(' ', '') for x, y in zip(A, B)])
    return np.column_stack([
        nospace, cp(fuzz.ratio, A, B), cp(fuzz.token_sort_ratio, A, B), cp(fuzz.token_set_ratio, A, B), cp(fuzz.partial_ratio, A, B),
        cp(distance.JaroWinkler.normalized_similarity, A, B), shared, left, digits, (fa == fb) & (fa != ''),
        (fa != fb) & (fa != '') & (fb != ''), (TA == TB) & ~miss, np.where(miss, np.nan, cp(fuzz.ratio, TA, TB)), miss, inname,
        np.minimum(la, lb), np.abs(la - lb), np.full(len(a), side == 'buyers')]).astype(np.float32)


def number_answer(p, pairs):
    """1 same company number, 0 different numbers of the same length, -1 cannot tell."""
    num = np.where(p['shared'].to_numpy(), '', p['num'].to_numpy())
    a, b = num[pairs['a'].to_numpy()], num[pairs['b'].to_numpy()]
    known = (a != '') & (b != '') & (np.char.str_len(a.astype(str)) == np.char.str_len(b.astype(str)))
    return np.where(known, (a == b).astype(int), -1)


def train(X, y, seed=8031):
    rng = np.random.default_rng(seed)
    know = np.flatnonzero(y >= 0)
    know = rng.choice(know, min(len(know), 600_000), replace=False)
    m = HistGradientBoostingClassifier(max_iter=250, learning_rate=0.08, max_leaf_nodes=48, min_samples_leaf=60,
                                       l2_regularization=1.0, random_state=seed)
    return m.fit(X[know], y[know])


class Groups:
    """Union-find that remembers the company numbers in each group and refuses to join contradicting ones."""

    def __init__(self, nums, cores, alike):
        self.up, self.cores, self.alike = list(range(len(nums))), cores, alike
        self.nums = [{len(x): x} if x else {} for x in nums]

    def top(self, x):
        while self.up[x] != x:
            self.up[x] = self.up[self.up[x]]
            x = self.up[x]
        return x

    def join(self, x, y, guard=True):
        x, y = self.top(x), self.top(y)
        if x == y:
            return True
        nx, ny = self.nums[x], self.nums[y]
        if guard and any(k in ny and ny[k] != v and not close(v, ny[k]) for k, v in nx.items()):
            return False
        if guard != 'number' and fuzz.token_sort_ratio(self.cores[x], self.cores[y]) < self.alike:
            return False  # the main names of the two groups must also agree, or A~B~C~D chains strangers together
        self.up[y] = x
        for k, v in ny.items():
            nx.setdefault(k, v)
        return True


def close(a, b):
    """One wrong or swapped digit is a typing error, not another company. Only used when the names already agree."""
    d = [i for i in range(len(a)) if a[i] != b[i]]
    return len(d) == 1 or len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]]


def group(p, pairs, score, same, twin, cut, low, alike):
    nums = np.where(p['shared'].to_numpy(), '', p['num'].to_numpy()).tolist()
    size = p['n'].to_numpy()
    g = Groups(nums, p['core'].to_list(), alike)
    rank = score + (same == 1) * 1.0 + twin * 1.0
    ok = (score >= cut) | ((same == 1) & (score >= low)) | twin
    order = np.flatnonzero(ok)
    order = order[np.argsort(-rank[order], kind='stable')]
    a, b = pairs['a'].to_numpy(), pairs['b'].to_numpy()
    for i in order.tolist():
        x, y = g.top(int(a[i])), g.top(int(b[i]))
        if size[x] < size[y]:
            x, y = y, x  # the group is always named after its most common spelling
        g.join(x, y, 'number' if same[i] == 1 else not twin[i])
    return np.array([g.top(i) for i in range(len(nums))])


# Chosen on the practice labels (see evaluate.py), never on the test labels.
#   cut    score needed to join two names        low    the same when they share a company number
#   alike  how close the main names of two groups must be (0-100)
SETTINGS = {'buyers': dict(cut=0.50, low=0.10, alike=55), 'wins': dict(cut=0.65, low=0.10, alike=50)}


def run(side, log=print):
    t0 = time.time()
    say = lambda s: log(f'[{side} {time.time() - t0:4.0f}s] {s}')
    df = drop_junk_numbers(spellings(side))
    df, p = make_profiles(df)
    say(f'{len(df)} spellings, {len(p)} profiles')
    pairs = candidate_pairs(p)
    say(f'{len(pairs)} likely pairs')
    X, y = features(p, pairs, side), number_answer(p, pairs)
    say(f'features done, {(y == 1).sum()} pairs with the same number, {(y == 0).sum()} with different numbers')
    twin = (X[:, FEATURES.index('same_core')] == 1) & (X[:, FEATURES.index('town_same')] == 1)
    model = train(X, np.where(twin & (y == 0), -1, y))  # same name, same town, other number: not a safe example of "different"
    score = model.predict_proba(X)[:, 1].astype(np.float32)
    say('model trained')
    entity = group(p, pairs, score, y, twin, **SETTINGS[side])
    # stable name for a group: the profile seen most often
    p = p.with_columns(g=pl.Series(entity)).sort('n', descending=True).with_columns(
        entity=(pl.lit('B-' if side == 'buyers' else 'W-') + pl.col('country').first().over('g') + '-' +
                pl.struct(pl.col('core').first().over('g'), pl.col('k').first().over('g')).hash(1).cast(pl.String)),
        entity_name=pl.col('name').first().over('g')).sort('p')
    # shown name: the spelling used most, with a small preference for short ones ("Rai" over "Rai - Direzione Acquisti/...")
    shown = (df.join(p.select('p', 'entity'), on='p').group_by('entity', 'name').agg(pl.col('n').sum())
             .with_columns(v=pl.col('n') / pl.col('name').str.len_chars().clip(25).cast(pl.Float64).sqrt())
             .sort(['v', 'name'], descending=[True, False]).group_by('entity', maintain_order=True).agg(best=pl.col('name').first()))
    p = p.join(shown, on='entity', how='left').with_columns(entity_name='best').drop('best').sort('p')
    MATCH.mkdir(parents=True, exist_ok=True)
    out = df.join(p.select('p', 'entity', 'entity_name'), on='p').select('country', 'name', 'town', 'national_id', 'entity', 'entity_name', 'n')
    out.write_parquet(MATCH / f'{side}.parquet')
    p.drop('g').write_parquet(MATCH / f'{side}_profiles.parquet')
    pairs.with_columns(score=pl.Series(score), same=pl.Series(y)).write_parquet(MATCH / f'{side}_pairs.parquet')
    say(f"{out['entity'].n_unique()} entities from {df.select('country', 'name').n_unique()} names")


if __name__ == '__main__':
    for s in sys.argv[1:] or ['buyers', 'wins']:
        run(s, lambda x: print(x, flush=True))
