"""warehouse -> the small files the app opens (app/data). Runs only after every dbt test passed.

python -m eubuyers.export
"""
import json
import re

import duckdb

from .match.names import flat, split_name
from .paths import DATA, HERE, WAREHOUSE

APP = HERE / 'app' / 'data'
TABLES = ['p_buyers', 'p_tenders', 'p_wins_abroad', 'p_open', 'p_cpv']


# what the reader must know, shown word for word in the app
LIMITS = [
    'Only winners with a foreign address count as foreign. A foreign company that bids through its local branch looks like a home company.',
    'About half of the notices of January 2024 have no winner in our data. TED was changing formats, and neither of its two open sources says who won those.',
    'Tenders below the EU size limits are often not in TED at all. The limits start at roughly €140,000 for goods and services and €5.4 million for works.',
    'Many buyers do not say how big the winner is, so contracts to small companies are undercounted.',
    'Values are what the buyer typed. We leave out ceilings of framework agreements, amounts under €500, fillers such as 9,999,999 and amounts that cannot be true. Some errors will remain.',
    'We see who won, not who tried. A buyer with nothing abroad may never have had a foreign bid.']


FIRM = re.compile('compan|kompan|group|consult|institut|universit|agenc|cent(er|re|ar|rum)|servi|studio|syst|tech|media|solution|associa|hotel')


def people(db):
    """Winner names that may belong to a private person: two to four words, no company form, no word that companies use."""
    names = [r[0] for r in db.execute('select distinct company_name from p_wins_abroad where company_name is not null').fetchall()]
    seen = {}
    for (n,) in db.execute("select distinct company_name from win_values using sample 300000 rows (reservoir, 1)").fetchall():
        if split_name(n)[1]:
            for w in set(flat(n).split()):
                seen[w] = seen.get(w, 0) + 1
    return [n for n in names if not split_name(n)[1] and 2 <= len(flat(n).split()) <= 4 and not any(c.isdigit() for c in n)
            and not FIRM.search(flat(n)) and all(seen.get(w, 0) < 40 for w in flat(n).split())]


def checks():
    read = lambda f: json.loads((DATA / f'{f}.json').read_text(encoding='utf-8'))
    m = {s: {k: v for k, v in x.items() if k != 'mistakes'} for s, x in read('matching_test').items()}
    return {'backtest': read('backtest'), 'matching': m, 'lists': read('lists_check'), 'coverage': read('coverage'), 'limits': LIMITS}


def run():
    db = duckdb.connect(str(WAREHOUSE), read_only=True)
    db.execute("set threads=4; set memory_limit='3GB'")
    hidden = people(db)
    db.execute('create temp table hidden (name varchar)')
    db.executemany('insert into hidden values (?)', [[n] for n in hidden])
    db.execute("""create temp view shown as select * replace (case when company_name in (select name from hidden) then null else company_name end
        as company_name) from p_wins_abroad""")
    # Irish and other portals add their own account number to the name: "University of Limerick_1124"
    db.execute(r"create temp view tidy as select * replace (regexp_replace(name, '(_\d+| \(ID \d+\))$', '') as name) from p_buyers")
    view = {'p_wins_abroad': 'shown', 'p_buyers': 'tidy'}
    APP.mkdir(parents=True, exist_ok=True)
    sizes = {}
    for t in TABLES:
        part = APP / f'{t}.part'
        db.execute(f"copy (from {view.get(t, t)}) to '{part.as_posix()}' (format parquet, compression zstd, compression_level 15)")
        part.replace(APP / f'{t}.parquet')
        sizes[t] = db.execute(f'select count(*) from {t}').fetchone()[0]
    for t in ('source_health', 'facts'):
        cur = db.execute(f'from {t}')
        cols = [c[0] for c in cur.description]
        (APP / f'{t}.json').write_text(json.dumps([dict(zip(cols, r)) for r in cur.fetchall()], default=str, ensure_ascii=False, indent=1),
                                       encoding='utf-8')
    (APP / 'checks.json').write_text(json.dumps(checks(), ensure_ascii=False, indent=1), encoding='utf-8')
    return sizes | {'names_hidden': len(hidden)}


if __name__ == '__main__':
    print(run())
