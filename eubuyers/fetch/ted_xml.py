"""The full XML of single notices, only where the API's flat lists cannot say which winner is from where.

python -m eubuyers.fetch.ted_xml 2026 [2025 ...] [--check]
Two groups are fetched: notices with foreign AND home winners, and notices whose winner lists do not line up.
--check also takes 300 other notices (fixed random choice) to measure how often the flat lists are right.
"""
import concurrent.futures as cf
import gzip
import json
import random
import sys

from .. import net
from ..paths import RAW

URL = 'https://ted.europa.eu/en/notice/{}/xml'


def file_for(number):
    return RAW / 'ted_xml' / number.split('-')[1] / f'{number}.xml.gz'


def winner_names(n):
    """Names in the order given. EU institutions repeat them per language: take the longest single list."""
    lists = list((n.get('winner-name') or {}).values())
    return [str(x).strip() for x in max(lists, key=len)] if lists else []


def line_up(names, countries):
    """The list of names that belongs to the list of countries, position by position, or None if unclear."""
    if len(names) == len(countries):
        return names
    unique = list(dict.fromkeys(names))
    if len(unique) == len(countries):
        return unique
    return None


def needs_xml(n):
    won = n.get('winner-country') or []
    if not won:
        return False
    foreign = set(won) - set(n.get('buyer-country') or [])
    mixed = foreign and len(set(won)) > 1
    return bool(mixed or (foreign and line_up(winner_names(n), won) is None))


def raw_notices(year):
    for f in sorted((RAW / 'ted_api/results' / str(year)).glob('*.jsonl.gz')):
        with gzip.open(f) as lines:
            for line in lines:
                yield from json.loads(line)['notices']


def fetch_one(number):
    path = file_for(number)
    if path.exists():
        return False
    raw = net.get(URL.format(number), pace=net.NOTICE)
    if b'<' not in raw[:200] or b'NoticeResult' not in raw:
        raise net.SourceDown(f'{number}: not a result notice')
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix('.part')
    part.write_bytes(gzip.compress(raw, 6))
    part.replace(path)
    return True


def fetch_year(year, check=False, log=print):
    want, other = [], []
    for n in raw_notices(year):
        (want if needs_xml(n) else other if n.get('winner-country') else []).append(n['publication-number'])
    if check:
        want += random.Random(8031).sample(sorted(other), min(300, len(other)))
    want = [n for n in want if not file_for(n).exists()]
    log(f'{year}: {len(want)} notices to fetch')
    failed = []
    with cf.ThreadPoolExecutor(3) as pool:  # three slow answers may overlap; the pace is still shared
        jobs = {pool.submit(fetch_one, n): n for n in want}
        for i, j in enumerate(cf.as_completed(jobs), 1):
            try:
                j.result()
            except net.SourceDown as e:
                failed.append(jobs[j])
                log(f'FAILED {e}')
            if i % 500 == 0:
                log(f'{year}: {i} of {len(want)}')
    log(f'{year}: done, {len(failed)} failed')
    return len(want) - len(failed), failed


if __name__ == '__main__':
    for y in [a for a in sys.argv[1:] if a.isdigit()]:
        fetch_year(int(y), '--check' in sys.argv, lambda s: print(s, flush=True))
