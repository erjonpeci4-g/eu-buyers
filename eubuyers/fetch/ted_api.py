"""TED search API, one publication day at a time.

python -m eubuyers.fetch.ted_api results 2025-01-01 2025-12-31 [--again]

Each day becomes one file: lake/raw/ted_api/<kind>/<year>/<day>.jsonl.gz, one line per API page, exactly as
received. A day is only saved when the number of notices equals the total the API itself reported, so a file
that exists is a complete day. Days already on disk are skipped: that is the incremental load. `--again` refills.
"""
import datetime as dt
import gzip
import json
import sys

from .. import net
from ..paths import RAW

URL = 'https://api.ted.europa.eu/v3/notices/search'
FIELDS = {
    # what was bought, by whom, from whom
    'results': '''publication-number publication-date notice-type notice-subtype notice-version procedure-identifier
        procedure-type buyer-name buyer-country buyer-identifier buyer-city buyer-country-sub buyer-legal-type
        classification-cpv contract-nature-main-lot title-proc title-lot
        winner-name winner-country winner-identifier winner-size winner-city organisation-country-tenderer
        winner-selection-status identifier-lot result-lot-identifier tender-lot-identifier tender-identifier
        tender-value tender-value-cur result-value-notice result-value-cur-notice total-value total-value-cur
        result-framework-maximum-value-notice framework-agreement-lot
        received-submissions-type-code received-submissions-type-val'''.split(),
    # tenders that can still be answered
    'open': '''publication-number publication-date notice-type notice-subtype procedure-identifier procedure-type
        notice-title buyer-name buyer-country buyer-identifier buyer-city classification-cpv title-proc title-lot
        contract-nature-main-lot estimated-value-proc estimated-value-cur-proc estimated-value-lot
        estimated-value-cur-lot framework-agreement-lot identifier-lot deadline-receipt-tender-date-lot
        deadline-receipt-request-date-lot submission-language sme-lot gpa-lot place-of-performance
        document-url-lot'''.split(),
}
ONLY_EFORMS = 'form-type=result AND notice-subtype=*'
STILL_OPEN = ('form-type=competition AND notice-subtype=* AND '
              '(deadline-receipt-tender-date-lot>={0:%Y%m%d} OR deadline-receipt-request-date-lot>={0:%Y%m%d})')


def pages(query, fields):
    """Every page of a query, as raw bytes. Raises if the pages do not add up to the reported total."""
    token, got, total = None, 0, None
    while total is None or got < total:
        body = {'query': query, 'fields': fields, 'limit': 250, 'paginationMode': 'ITERATION', 'scope': 'ALL'}
        if token:
            body['iterationNextToken'] = token
        raw = net.get(URL, body, pace=net.API)
        page = json.loads(raw)
        total = page['totalNoticeCount'] if total is None else total
        if not page['notices']:
            break
        got += len(page['notices'])
        token = page.get('iterationNextToken')
        yield raw.replace(b'\n', b' ')
        if not token:
            break
    if got != total:
        raise net.SourceDown(f'{query}: got {got} of {total} notices')


def file_for(kind, day):
    return RAW / 'ted_api' / kind / str(day.year) / f'{day}.jsonl.gz'


def fetch_day(kind, day, again=False):
    """results: everything published that day. open: everything still open on that day, one snapshot.
    Returns the number of notices, or None if the day was already here."""
    path = file_for(kind, day)
    if path.exists() and not again and (kind == 'open' or dt.date.fromtimestamp(path.stat().st_mtime) > day):
        return None  # a day fetched on the day itself may still grow, so it is fetched once more later
    query = f'publication-date={day:%Y%m%d} AND {ONLY_EFORMS}' if kind == 'results' else STILL_OPEN.format(day)
    rows = list(pages(query, FIELDS[kind]))
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix('.part')
    with gzip.open(part, 'wb', 6) as f:
        f.writelines(r + b'\n' for r in rows)
    part.replace(path)
    return sum(len(json.loads(r)['notices']) for r in rows)


def fetch_range(kind, first, last, again=False, log=print):
    """Goes on when a day fails, and reports the failed days at the end so they can be refilled."""
    failed, new = [], 0
    day = first
    while day <= min(last, dt.date.today()):
        try:
            # TED publishes on working days only
            n = fetch_day(kind, day, again) if day.weekday() < 5 else None
            if n is not None:
                new += n
                log(f'{kind} {day}: {n}')
        except net.SourceDown as e:
            failed.append(day)
            log(f'{kind} {day}: FAILED {e}')
        day += dt.timedelta(1)
    return new, failed


if __name__ == '__main__':
    kind, first, last = sys.argv[1], *map(dt.date.fromisoformat, sys.argv[2:4])
    new, failed = fetch_range(kind, first, last, '--again' in sys.argv, lambda s: print(s, flush=True))
    print(f'{new} new notices, {len(failed)} failed days: {failed}')
    sys.exit(bool(failed))
