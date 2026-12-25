"""warehouse -> the small files the app opens (app/data). Runs only after every dbt test passed.

python -m eubuyers.export
"""
import json

import duckdb

from .paths import HERE, PUBLISH, WAREHOUSE

APP = HERE / 'app' / 'data'
TABLES = ['p_buyers', 'p_tenders', 'p_wins_abroad', 'p_open', 'p_cpv']


def run():
    db = duckdb.connect(str(WAREHOUSE), read_only=True)
    db.execute("set threads=4; set memory_limit='3GB'")
    APP.mkdir(parents=True, exist_ok=True)
    PUBLISH.mkdir(parents=True, exist_ok=True)
    sizes = {}
    for t in TABLES:
        part = APP / f'{t}.part'
        db.execute(f"copy (from {t}) to '{part.as_posix()}' (format parquet, compression zstd, compression_level 15)")
        part.replace(APP / f'{t}.parquet')
        sizes[t] = db.execute(f'select count(*) from {t}').fetchone()[0]
    for t in ('source_health', 'facts'):
        cur = db.execute(f'from {t}')
        cols = [c[0] for c in cur.description]
        (APP / f'{t}.json').write_text(json.dumps([dict(zip(cols, r)) for r in cur.fetchall()], default=str, ensure_ascii=False, indent=1),
                                       encoding='utf-8')
    return sizes


if __name__ == '__main__':
    print(run())
