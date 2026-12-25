"""How often are the API's flat lists right about which winner is from where?  python -m eubuyers.check.lists

The search API returns winners and countries as two lists. We pair them by position. Here the pairing is compared with the
full notice (XML), which links them properly, for 300 randomly chosen notices a year.
"""
import concurrent.futures as cf
import datetime as dt
import gzip
import json
import random

from ..clean import text
from ..countries import iso2
from ..fetch import ted_xml
from ..notice_xml import parse
from ..paths import DATA


def one(year):
    other = {n['publication-number']: n for n in ted_xml.raw_notices(year) if n.get('winner-country') and not ted_xml.needs_xml(n)}
    pick = random.Random(8031).sample(sorted(other), min(300, len(other)))
    right = wrong = unclear = 0
    for k in pick:
        path = ted_xml.file_for(k)
        if not path.exists():
            continue
        truth = {(text(r['name']), r['country']) for r in parse(gzip.decompress(path.read_bytes()))}
        n = other[k]
        won, names = [iso2(c) for c in n['winner-country']], ted_xml.winner_names(n)
        lined = ted_xml.line_up(names, won)
        got = set(zip(map(text, lined), won)) if lined else {(text(x), won[0]) for x in names} if len(set(won)) == 1 else None
        if not got or not truth:  # no winner name given, or lists of unequal length
            unclear += 1
        elif {c for _, c in got} == {c for _, c in truth}:
            right += 1
        else:
            wrong += 1
    return dict(checked=right + wrong, countries_right=right, wrong=wrong, unclear=unclear)


def run():
    years = range(2023, dt.date.today().year + 1)
    with cf.ProcessPoolExecutor(4) as pool:
        out = dict(zip(years, pool.map(one, years)))
    (DATA / 'lists_check.json').write_text(json.dumps(out, indent=1))
    return out


if __name__ == '__main__':
    print(run())
