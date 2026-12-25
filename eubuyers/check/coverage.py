"""How many award notices are we missing, month by month?  python -m eubuyers.check.coverage

TED's own total of award notices per month, against the notices we hold with a winner or a stated result.
The hole: notices still sent in the old format after the CSV files end (2023). TED's search does not say who won those.
"""
import calendar
import datetime as dt
import json

import duckdb

from .. import net
from ..fetch.ted_api import URL
from ..paths import CLEAN, DATA


def total(query):
    return json.loads(net.get(URL, {'query': query, 'fields': ['publication-number'], 'limit': 1, 'scope': 'ALL'}, pace=net.API))['totalNoticeCount']


def run(first=(2023, 7), last=(2026, 11)):
    db = duckdb.connect()
    ours = dict(db.execute(f"select strftime(day, '%Y-%m'), count(distinct notice_id) from read_parquet('{(CLEAN / 'notices').as_posix()}/*.parquet')"
                           " group by 1").fetchall())
    out, (y, m) = [], first
    while (y, m) <= last:
        between = f'publication-date>={y}{m:02}01 AND publication-date<={y}{m:02}{calendar.monthrange(y, m)[1]}'
        every, new = total(f'form-type=result AND {between}'), total(f'form-type=result AND notice-subtype=* AND {between}')
        out.append(dict(month=f'{y}-{m:02}', ted=every, ted_new_format=new, ours=ours.get(f'{y}-{m:02}', 0)))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    (DATA / 'coverage.json').write_text(json.dumps(out, indent=1))
    return out


if __name__ == '__main__':
    for r in run():
        print(r['month'], r['ted'], r['ted_new_format'], r['ours'], f"{r['ours'] / r['ted']:.0%}")
