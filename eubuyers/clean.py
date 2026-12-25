"""raw -> clean. Turns both TED formats into the same three tables, one Parquet file per source file.

python -m eubuyers.clean [--again]

notices   one row per award notice
buyers    one row per notice and buyer
wins      one row per notice and winning company. `linked` says how we know which country and value belong to it:
          'given' (old CSV: stated per award), 'single' (only one winner), 'lists' (API lists line up),
          'xml' (read from the notice itself), 'unclear' (country known only for the notice, not used per company)
Only files whose raw source is newer are redone.
"""
import concurrent.futures as cf
import datetime as dt
import gzip
import json
import statistics
import sys
import zipfile
from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from .countries import iso2
from .fetch import ted_csv, ted_xml
from .notice_xml import parse
from .paths import CLEAN, RAW

T, F, I, B, D = pa.string(), pa.float64(), pa.int32(), pa.bool_(), pa.date32()
SCHEMA = {
    'notices': pa.schema([('notice_id', T), ('source', T), ('day', D), ('notice_type', T), ('procedure_id', T), ('country', T),
                          ('cpv', T), ('kind', T), ('title', T), ('framework', B), ('awarded', B), ('n_lots', I), ('lots', pa.list_(T)),
                          ('value', F), ('currency', T), ('bids', F), ('sme_bids', F), ('n_buyers', I)]),
    'buyers': pa.schema([('notice_id', T), ('pos', I), ('name', T), ('national_id', T), ('town', T), ('country', T), ('type', T)]),
    'wins': pa.schema([('notice_id', T), ('pos', I), ('name', T), ('national_id', T), ('town', T), ('country', T), ('size', T),
                       ('lots', pa.list_(T)), ('value', F), ('currency', T), ('bids', F), ('joint', B), ('linked', T)]),
}


def number(x):
    try:
        x = float(x)
        return x if x == x and abs(x) != float('inf') else None
    except (TypeError, ValueError):
        return None


def text(x, limit=300):
    x = ' '.join(str(x).split()) if x is not None else ''
    return x[:limit] or None


def one_language(by_language):
    """EU institutions write everything in 24 languages: prefer English, otherwise the longest list."""
    if not by_language:
        return []
    v = by_language.get('eng') or max(by_language.values(), key=lambda v: len(v) if isinstance(v, list) else 1)
    return v if isinstance(v, list) else [v]


def at(xs, i, n):
    """xs[i] only when xs really has one entry per company."""
    return xs[i] if xs and len(xs) == n else None


def bids_of(n, code):
    """Tenders received, the middle value over the lots of the notice."""
    codes, vals = n.get('received-submissions-type-code') or [], n.get('received-submissions-type-val') or []
    if len(codes) != len(vals):
        return None
    got = [v for c, v in zip(codes, map(number, vals)) if c == code and v is not None and 0 <= v < 10000]
    return statistics.median(got) if got else None


def from_eforms(n):
    """One API notice -> (notice row, buyer rows, win rows)."""
    nid = n['publication-number']
    won = [iso2(c) for c in n.get('winner-country') or []]
    buyers = [text(x) for x in one_language(n.get('buyer-name'))]
    bc = [iso2(c) for c in n.get('buyer-country') or []]
    status = n.get('winner-selection-status') or []
    lots = list(dict.fromkeys(n.get('result-lot-identifier') or n.get('identifier-lot') or []))
    value = number(n.get('result-value-notice')) or number(n.get('total-value'))
    currency = (n.get('result-value-cur-notice') or n.get('total-value-cur') or n.get('tender-value-cur'))
    currency = currency[0] if isinstance(currency, list) else currency
    tenders = [number(v) for v in n.get('tender-value') or []]
    if value is None and tenders and None not in tenders:
        value, currency = sum(tenders), (n.get('tender-value-cur') or [None])[0]
    frame = n.get('framework-agreement-lot') or []
    bids = bids_of(n, 'tenders')
    notice = dict(notice_id=nid, source='eforms', day=n['publication-date'][:10], notice_type=n.get('notice-type'),
                  procedure_id=n.get('procedure-identifier'), country=bc[0] if bc else None,
                  cpv=(n.get('classification-cpv') or [None])[0], kind=(n.get('contract-nature-main-lot') or [None])[0],
                  title=text((one_language(n.get('title-proc')) or [None])[0]),
                  framework=any(f != 'none' for f in frame) if frame else None,
                  awarded=bool(won) or 'selec-w' in status, n_lots=len(lots), lots=lots, value=value, currency=currency,
                  bids=bids, sme_bids=bids_of(n, 't-sme'), n_buyers=max(1, len(buyers)))
    k = len(buyers)
    ids, towns, types = n.get('buyer-identifier'), one_language(n.get('buyer-city')), n.get('buyer-legal-type')
    b = [dict(notice_id=nid, pos=i, name=x, national_id=text(at(ids, i, k), 60), town=text(at(towns, i, k), 80),
              country=at(bc, i, k) or notice['country'], type=at(types, i, k)) for i, x in enumerate(buyers)]

    path = ted_xml.file_for(nid)
    if won and path.exists():
        rows = parse(gzip.decompress(path.read_bytes()))
        if rows:
            return notice, b, [dict(r, notice_id=nid, pos=i, linked='xml') for i, r in enumerate(rows)]
    names = ted_xml.winner_names(n)
    if not won or not names:
        return notice, b, []
    lined = ted_xml.line_up(names, won)
    unique = list(dict.fromkeys(names))
    companies = lined if lined else unique
    k = len(companies)
    same = won[0] if len(set(won)) == 1 else None
    ids, sizes, towns = n.get('winner-identifier'), n.get('winner-size') or [], n.get('winner-city')
    size = sizes[0] if len(set(sizes)) == 1 else None
    how = 'single' if len(unique) == 1 else 'lists' if lined else 'unclear'
    w, seen = [], set()
    for i, x in enumerate(companies):
        x = text(x)
        if not x or x in seen:
            continue
        seen.add(x)
        w.append(dict(notice_id=nid, pos=len(w), name=x, national_id=text(at(ids, i, k), 60), town=text(at(towns, i, k), 80),
                      country=won[i] if lined else same, size=at(sizes, i, k) or size, lots=lots if how == 'single' else None,
                      value=value if how == 'single' else None, currency=currency, bids=bids, joint=False, linked=how))
    return notice, b, w


def write(tables, stem):
    for name, rows in tables.items():
        path = CLEAN / name / f'{stem}.parquet'
        path.parent.mkdir(parents=True, exist_ok=True)
        if name == 'notices':
            for r in rows:
                r['day'] = dt.date.fromisoformat(r['day'])
        pq.write_table(pa.Table.from_pylist(rows, SCHEMA[name]), path.with_suffix('.part'), compression='zstd')
        path.with_suffix('.part').replace(path)


def clean_day(path):
    tables, seen = {'notices': [], 'buyers': [], 'wins': []}, set()
    with gzip.open(path) as lines:
        for line in lines:
            for n in json.loads(line)['notices']:
                if n['publication-number'] in seen:
                    continue
                seen.add(n['publication-number'])
                a, b, w = from_eforms(n)
                tables['notices'].append(a)
                tables['buyers'] += b
                tables['wins'] += w
    write(tables, path.name.split('.')[0])
    return len(seen)


OLD = '''
create temp table a as select
  regexp_extract(TED_NOTICE_URL, '(\\d+-\\d{{4}})', 1) as notice_id, *,
  strptime(DT_DISPATCH, '%d/%m/%y')::date as day, try_cast(AWARD_VALUE_EURO as double) as award_value,
  try_cast(NUMBER_OFFERS as double) as offers, coalesce(nullif(ID_LOT_AWARDED, ''), 'award-' || ID_AWARD) as lot
from read_csv('{csv}', all_varchar=true, header=true, quote='"', escape='"', max_line_size=20000000)
where coalesce(CANCELLED, '0') = '0' and ID_TYPE in ('3', '6', '18', '21', '22', '23');
'''


def clean_csv(year):
    """The old format, one row per award with joint winners glued together by '---'."""
    folder = CLEAN / 'tmp'
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ted_csv.file_for(year)) as z:
        name = next(i for i in z.namelist() if i.lower().endswith('.csv'))
        csv = Path(z.extract(name, folder / str(year)))
    db = duckdb.connect()
    db.execute("set threads=4; set memory_limit='4GB'; set preserve_insertion_order=false")
    db.create_function('iso2', iso2, ['VARCHAR'], 'VARCHAR', null_handling='special')
    db.execute(OLD.format(csv=csv.as_posix()))
    out = {k: (CLEAN / k / f'csv-{year}.parquet') for k in SCHEMA}
    for p in out.values():
        p.parent.mkdir(parents=True, exist_ok=True)
    db.execute("create temp table codes as select distinct c, iso2(c) as iso from (select ISO_COUNTRY_CODE c from a union "
               "select unnest(string_split(WIN_COUNTRY_CODE, '---')) from a) where c is not null")
    db.execute(f"""copy (select notice_id, 'csv' as source, min(day) as day, 'can-old' as notice_type, null::varchar as procedure_id,
        any_value(k.iso) as country, any_value(CPV) as cpv,
        any_value(case TYPE_OF_CONTRACT when 'W' then 'works' when 'U' then 'supplies' when 'S' then 'services' end) as kind,
        any_value(left(TITLE, 300)) as title, bool_or(B_FRA_AGREEMENT = 'Y') as framework, bool_or(WIN_NAME is not null) as awarded,
        count(distinct lot)::int as n_lots, null::varchar[] as lots,
        coalesce(any_value(try_cast(VALUE_EURO_FIN_1 as double)), any_value(try_cast(VALUE_EURO as double))) as value, 'EUR' as currency,
        median(offers) filter (offers < 10000) as bids, median(try_cast(NUMBER_TENDERS_SME as double)) as sme_bids,
        any_value(len(string_split(CAE_NAME, '---')))::int as n_buyers
        from a left join codes k on k.c = ISO_COUNTRY_CODE group by notice_id)
        to '{out['notices'].as_posix()}' (format parquet, compression zstd)""")
    db.execute(f"""copy (select notice_id, (i - 1)::int as pos, left(trim(regexp_replace(n[i], '\\s+', ' ', 'g')), 300) as name,
        case when len(d) = len(n) then left(d[i], 60) end as national_id, case when len(t) = len(n) then t[i] end as town,
        iso as country, type from (
          select *, unnest(generate_series(1, least(len(n), 40))) as i from (
            select notice_id, any_value(string_split(CAE_NAME, '---')) as n, any_value(string_split(CAE_NATIONALID, '---')) as d,
              any_value(string_split(CAE_TOWN, '---')) as t, any_value(k.iso) as iso, any_value(CAE_TYPE) as type
            from a left join codes k on k.c = ISO_COUNTRY_CODE where CAE_NAME is not null group by notice_id)))
        to '{out['buyers'].as_posix()}' (format parquet, compression zstd)""")
    db.execute(f"""copy (
        with each as (select notice_id, lot, offers, award_value, unnest(generate_series(1, len(n))) as i, * exclude (notice_id, lot, offers, award_value)
          from (select notice_id, lot, offers, award_value, string_split(WIN_NAME, '---') n, string_split(WIN_COUNTRY_CODE, '---') c,
            string_split(WIN_NATIONALID, '---') d, string_split(WIN_TOWN, '---') t, string_split(B_CONTRACTOR_SME, '---') s
            from a where WIN_NAME is not null)),
        one as (select notice_id, lot, offers, award_value, len(n) > 1 as joint,
          left(trim(regexp_replace(n[i], '\\s+', ' ', 'g')), 300) as name,
          case when len(c) = len(n) then c[i] when len(list_distinct(c)) = 1 then c[1] end as c,
          case when len(d) = len(n) then left(d[i], 60) end as d, case when len(t) = len(n) then t[i] end as t,
          case when len(s) = len(n) then s[i] end as s from each)
        select notice_id, (row_number() over (partition by notice_id order by name) - 1)::int as pos, name, any_value(d) as national_id,
          any_value(t) as town, any_value(k.iso) as country, max(case s when 'Y' then 'sme' when 'N' then 'large' end) as size,
          list(distinct lot) as lots, sum(award_value) as value, 'EUR' as currency, median(offers) filter (offers < 10000) as bids,
          bool_or(joint) as joint, 'given' as linked
        from one left join codes k on k.c = one.c where name <> '' group by notice_id, name)
        to '{out['wins'].as_posix()}' (format parquet, compression zstd)""")
    rows = db.execute('select count(*), count(distinct notice_id) from a').fetchone()
    db.close()
    csv.unlink()
    return rows


OPEN = pa.schema([('notice_id', T), ('day', D), ('notice_type', T), ('procedure_id', T), ('procedure', T), ('country', T), ('buyer', T),
                  ('buyer_national_id', T), ('buyer_town', T), ('buyer_country', T), ('cpv', T), ('cpvs', pa.list_(T)), ('kind', T),
                  ('title', T), ('headline', T), ('deadline', D), ('last_deadline', D), ('value', F), ('currency', T), ('framework', B),
                  ('n_lots', I), ('languages', pa.list_(T)), ('sme_friendly', B), ('gpa', B), ('documents', T), ('snapshot', D)])


def clean_open(path):
    """Tenders still open on the day of the snapshot. A corrected notice replaces the earlier one of the same procedure."""
    snapshot = dt.date.fromisoformat(path.name.split('.')[0])
    rows = {}
    with gzip.open(path) as lines:
        for line in lines:
            for n in json.loads(line)['notices']:
                ends = [dt.date.fromisoformat(d[:10]) for k in ('deadline-receipt-tender-date-lot', 'deadline-receipt-request-date-lot')
                        for d in n.get(k) or []]
                ends = [d for d in ends if d >= snapshot]
                if not ends:
                    continue
                names, countries = one_language(n.get('buyer-name')), n.get('buyer-country') or [None]
                k = len(names)
                value, currency = number(n.get('estimated-value-proc')), n.get('estimated-value-cur-proc')
                lots = [number(v) for v in n.get('estimated-value-lot') or []]
                if value is None and lots and None not in lots:
                    value, currency = sum(lots), n.get('estimated-value-cur-lot')
                currency = currency[0] if isinstance(currency, list) and currency else currency or None
                frame, cpvs = n.get('framework-agreement-lot') or [], n.get('classification-cpv') or []
                docs = n.get('document-url-lot') or [None]
                docs = docs if isinstance(docs, list) else one_language(docs)
                rows.setdefault(n.get('procedure-identifier') or n['publication-number'], []).append(dict(
                    notice_id=n['publication-number'], day=dt.date.fromisoformat(n['publication-date'][:10]),
                    notice_type=n.get('notice-type'), procedure_id=n.get('procedure-identifier'), procedure=n.get('procedure-type'),
                    country=iso2(countries[0]), buyer=text(names[0]) if names else None,
                    buyer_national_id=text(at(n.get('buyer-identifier'), 0, k), 60), buyer_town=text(at(one_language(n.get('buyer-city')), 0, k), 80),
                    buyer_country=iso2(countries[0]), cpv=cpvs[0] if cpvs else None, cpvs=list(dict.fromkeys(cpvs)),
                    kind=(n.get('contract-nature-main-lot') or [None])[0], title=text((one_language(n.get('title-proc')) or [None])[0]),
                    headline=text((one_language(n.get('notice-title')) or [None])[0]), deadline=min(ends), last_deadline=max(ends),
                    value=value, currency=currency, framework=any(f != 'none' for f in frame) if frame else None,
                    n_lots=len(set(n.get('identifier-lot') or [])), languages=sorted(set(n.get('submission-language') or [])),
                    sme_friendly=any(str(x).lower() == 'true' for x in n.get('sme-lot') or []) if n.get('sme-lot') else None,
                    gpa=any(str(x).lower() == 'true' for x in n.get('gpa-lot') or []) if n.get('gpa-lot') else None,
                    documents=text(docs[0], 500) if docs else None, snapshot=snapshot))
    latest = [max(v, key=lambda r: (r['day'], int(r['notice_id'].split('-')[0]))) for v in rows.values()]
    out = CLEAN / 'open'
    out.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(latest, OPEN), out / 'latest.part', compression='zstd')
    (out / 'latest.part').replace(out / 'latest.parquet')
    return len(latest)


def clean_rates():
    with zipfile.ZipFile(RAW / 'ecb/eurofxref-hist.zip') as z:
        head, *lines = [x.split(',') for x in z.read(z.namelist()[0]).decode().splitlines() if x]
    rows = [dict(day=dt.date.fromisoformat(r[0]), currency=c.strip(), rate=number(v)) for r in lines
            for c, v in zip(head[1:], r[1:]) if c.strip() and number(v)]
    CLEAN.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows, pa.schema([('day', D), ('currency', T), ('rate', F)])), CLEAN / 'rates.parquet')
    db = duckdb.connect()
    db.execute(f"copy (select * from read_csv('{(RAW / 'cpv/cpv_en.csv').as_posix()}', header=true)) to '{(CLEAN / 'cpv.parquet').as_posix()}'")
    return len(rows)


def newer(raw, stem):
    out = CLEAN / 'wins' / f'{stem}.parquet'
    return not out.exists() or out.stat().st_mtime < raw.stat().st_mtime


def run(again=False, log=print):
    xml_new = {}  # days whose XML arrived after the day was cleaned are redone too
    for f in (RAW / 'ted_xml').glob('*/*.xml.gz') if (RAW / 'ted_xml').exists() else ():
        y = f.parent.name
        xml_new[y] = max(xml_new.get(y, 0), f.stat().st_mtime)
    days = sorted((RAW / 'ted_api/results').glob('*/*.jsonl.gz'))
    todo = []
    for f in days:
        out = CLEAN / 'wins' / f'{f.name.split(".")[0]}.parquet'
        if again or newer(f, f.name.split('.')[0]) or out.stat().st_mtime < xml_new.get(f.parent.name, 0):
            todo.append(f)
    for f in sorted((RAW / 'ted_csv').glob('can-*.zip')):
        y = f.stem.split('-')[1]
        if again or newer(f, f'csv-{y}'):
            log(f'csv {y}: %d award rows, %d notices' % clean_csv(int(y)))
    total = 0
    with cf.ProcessPoolExecutor(4) as pool:
        for n in pool.map(clean_day, todo, chunksize=4):
            total += n
    log(f'eForms: {len(todo)} of {len(days)} days cleaned, {total} notices')
    log(f'rates: {clean_rates()} rows')
    snapshots = sorted((RAW / 'ted_api/open').glob('*/*.jsonl.gz'))
    if snapshots:
        log(f'open tenders: {clean_open(snapshots[-1])} from {snapshots[-1].name[:10]}')
    return len(todo), total


if __name__ == '__main__':
    run('--again' in sys.argv, lambda s: print(s, flush=True))
