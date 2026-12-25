"""Picks the pairs to be labelled by reading. python -m eubuyers.match.sample

Per side 5 score bands x 2 sets (practice, test). Bands make sure the hard middle is seen; each pair keeps the size of its
band, so the measured precision and recall stand for ALL likely pairs, not just the sample. Scores are not shown to the reader.
"""
import polars as pl

from ..paths import DATA, MATCH

BANDS = [(0, .05, 24), (.05, .4, 34), (.4, .8, 34), (.8, .95, 30), (.95, 1.01, 28)]  # from, to, pairs per set

out = []
for side in ('buyers', 'wins'):
    p = pl.read_parquet(MATCH / f'{side}_profiles.parquet').select('p', 'country', 'name', 't', 'num', 'shared', 'n')
    x = pl.read_parquet(MATCH / f'{side}_pairs.parquet')
    for i, (lo, hi, k) in enumerate(BANDS):
        band = x.filter((pl.col('score') >= lo) & (pl.col('score') < hi))
        got = band.sample(2 * k, seed=8031 + i, shuffle=True).with_columns(
            side=pl.lit(side), band=pl.lit(i), weight=pl.lit(len(band) / k), set=pl.Series(['practice', 'test'] * k))
        out.append(got)
    out[-len(BANDS):] = [pl.concat(out[-len(BANDS):]).join(p.select(a='p', country='country', name_a='name', town_a='t', num_a='num'), on='a')
                         .join(p.select(b='p', name_b='name', town_b='t', num_b='num'), on='b')]
df = pl.concat(out).sample(fraction=1, shuffle=True, seed=1).sort('set', 'side', maintain_order=True)
df = df.drop('a', 'b', 'same').rename({'score': 'score_when_sampled'}).with_row_index('id')
df.write_csv(DATA / 'pairs_to_label.csv')
print(df.group_by('set', 'side').len())
