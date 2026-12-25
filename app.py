"""EU Buyers, the local app. python app.py -> http://127.0.0.1:8031

Reads the small files in app/data (made by the pipeline) with DuckDB. Nothing is sent anywhere.
"""
import json
import mimetypes
import sys
import unicodedata
from bisect import bisect_left
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import duckdb

APP = Path(__file__).resolve().parent / 'app'
DATA, PORT = APP / 'data', 8031
NEED, SHOW = 5, 60     # tenders a buyer needs in a line of business to be listed, buyers listed
STRIP = 60             # newest tenders drawn as marks
# words people use for what the official list calls something else
ALSO = {'website': '72413', 'web design': '72413', 'app': '7223', 'software': '48', 'programming': '7223', 'it': '72', 'clothes': '18',
        't-shirts': '1833', 'uniforms': '1811', 'marketing': '7934', 'ads': '7934', 'design': '7993', 'windows': '4442', 'doors': '4422',
        'cleaning': '9091', 'interpreting': '7954', 'translation': '7953', 'solar': '0933', 'laptops': '3021', 'food': '15', 'wine': '1593',
        'call centre': '79512', 'call center': '79512', 'video': '9211', 'printing': '798', 'furniture': '39', 'steel': '4416', 'medicine': '336'}


def plain(x):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD', x.lower()) if not unicodedata.combining(c)).replace('ł', 'l').split())


class Store:
    def __init__(self):
        self.db = duckdb.connect()
        self.db.execute('set threads=4')
        for t in ('p_buyers', 'p_tenders', 'p_wins_abroad', 'p_open', 'p_cpv'):
            self.db.execute(f"create table {t} as from read_parquet('{(DATA / t).as_posix()}.parquet')")
        self.db.execute("alter table p_buyers add column plain varchar")
        self.db.execute("update p_buyers set plain = replace(strip_accents(lower(name)), 'ł', 'l')")
        self.about = {k: json.loads((DATA / f'{k}.json').read_text(encoding='utf-8')) for k in ('facts', 'source_health', 'checks')}
        self.prior = self.about['checks']['backtest']['prior']
        codes = self.db.execute('select code, label, tenders, abroad from p_cpv order by code').fetchall()
        self.codes, sums = [c[0] for c in codes], [0]
        for c in codes:
            sums.append(sums[-1] + c[2])
        self.lines = []  # every line of business with the tenders of everything below it
        for code, label, _, _ in codes:
            stem = code.rstrip('0')
            stem = stem if len(stem) > 1 else code[:2]
            n = sums[bisect_left(self.codes, stem.ljust(8, '~'))] - sums[bisect_left(self.codes, stem.ljust(8, '0'))]
            self.lines.append({'stem': stem, 'label': label.rstrip('.'), 'tenders': n, 'plain': plain(label)})
        self.by_stem = {x['stem']: x for x in self.lines}

    def ask(self, sql, args=()):
        cur = self.db.cursor().execute(sql, args)
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]

    def line(self, stem):
        x = self.by_stem.get(stem)
        if not x:
            raise KeyError('No such line of business.')
        up = stem[:-1]
        while len(up) >= 2 and up not in self.by_stem:
            up = up[:-1]
        return {'stem': stem, 'label': x['label'], 'tenders': x['tenders'],
                'wider': {'stem': up, 'label': self.by_stem[up]['label']} if len(up) >= 2 else None}

    def lines_like(self, q):
        q = plain(q)
        words = [w[:-1] if len(w) > 4 and w.endswith('s') else w for w in q.split()]
        if not words:
            return []
        hit = [x for x in self.lines if x['tenders'] and all(f' {w}' in ' ' + x['plain'].replace('-', ' ').replace('(', ' ') for w in words)]
        first = next((v for k, v in ALSO.items() if q == k or len(q) > 3 and k.startswith(q)), None)
        hit.sort(key=lambda x: (x['stem'] != first, not x['plain'].startswith(words[0]), -x['tenders']))
        if first and first in self.by_stem and (not hit or hit[0]['stem'] != first):
            hit.insert(0, self.by_stem[first])
        return [{k: x[k] for k in ('stem', 'label', 'tenders')} for x in hit[:8]]


S: Store = None
RANGE = 'cpv between rpad($stem, 8, \'0\')::int and rpad($stem, 8, \'9\')::int'
# the share abroad, pulled towards the buyer's country when the record is short
RANKED = f'''with x as (select t.*, b.country, b.eu_body from p_tenders t join p_buyers b on b.id = t.buyer where {RANGE}),
  m as (select sum(abroad::int) / count(*) as p from x where not eu_body),
  mc as (select country, (sum(abroad::int) + 20 * any_value(p)) / (count(*) + 20) as p from x, m where not eu_body group by 1),
  g as (select buyer, any_value(country) as country, any_value(eu_body) as eu_body, count(*) as n, sum(abroad::int)::int as f,
    sum(abroad_small::int)::int as small, median(bids) as bids, max(day) as last, count(eur) as priced, median(eur) as eur,
    list(abroad::int order by day desc, notice_id)[1:{STRIP}] as strip from x group by 1),
  r as (select g.*, (f + $prior * coalesce(mc.p, m.p)) / (n + $prior) as score from g cross join m left join mc using (country))'''


def buyers(q):
    stem, eu, where = q['stem'], q.get('eu') == '1', q.get('in', '')
    line = S.line(stem)
    args = {'stem': stem, 'prior': S.prior}
    keep = f"n >= {NEED} and f > 0 and last >= $since and ($eu or not eu_body) and ($where = '' or country = $where)"
    args |= {'since': str(int(S.about['facts'][0]['last_day'][:4]) - 2) + '-01-01', 'eu': eu, 'where': where}
    rows = S.ask(f'''{RANKED}, k as (select * from r where {keep}),
      w as (select buyer, list(company_country order by c desc)[1:5] as countries from (select buyer, company_country, count(distinct notice_id) c
        from p_wins_abroad where {RANGE} group by all) group by 1),
      o as (select buyer, count(*) as open from p_open where {RANGE} and deadline >= current_date and buyer is not null group by 1)
      select k.*, b.name, b.town, w.countries, coalesce(o.open, 0) as open, count(*) over () as total
      from k join p_buyers b on b.id = k.buyer left join w on w.buyer = k.buyer left join o on o.buyer = k.buyer
      order by score desc, n desc limit {SHOW}''', args)
    all_ = S.ask(f'''select count(*) as tenders, coalesce(sum(abroad::int), 0)::int as abroad, count(distinct t.buyer) as buyers
      from p_tenders t join p_buyers b on b.id = t.buyer where {RANGE} and ($eu or not eu_body)''', {'stem': stem, 'eu': eu})[0]
    places = S.ask(f'''{RANKED} select country, count(*) as n from r where {keep.replace("$where = ''", "true or $where = ''")} group by 1 order by 1''', args)
    home = S.ask(f'''select count(distinct notice_id) as n, count(distinct buyer) as buyers from p_wins_abroad where {RANGE}
      and company_country = $home''', {'stem': stem, 'home': q.get('from', '')})[0]
    home['ever'] = S.ask('select count(distinct notice_id) as n from p_wins_abroad where company_country = $home', {'home': q.get('from', '')})[0]['n']
    return {'line': line, 'rows': rows, 'all': all_, 'places': places, 'home': home,
            'open': S.ask(f'select count(*) as n from p_open where {RANGE} and deadline >= current_date', {'stem': stem})[0]['n']}


def buyer(q):
    who, stem = int(q['id']), q.get('stem', '')
    head = S.ask('select id, name, country, town, eu_body, spellings from p_buyers where id = $id', {'id': who})
    if not head:
        raise KeyError('No such buyer.')
    r, a = (RANGE, {'id': who, 'stem': stem}) if stem else ('true', {'id': who})
    return {'buyer': head[0], 'line': S.line(stem) if stem else None,
            'sum': S.ask(f'''select count(*) as n, coalesce(sum(abroad::int), 0)::int as f, coalesce(sum(abroad_small::int), 0)::int as small,
                median(bids) as bids, median(eur) as eur, min(day) as first, max(day) as last,
                list(abroad::int order by day desc, notice_id)[1:{STRIP * 3}] as strip from p_tenders where buyer = $id and {r}''', a)[0],
            'every': S.ask('select count(*) as n, coalesce(sum(abroad::int), 0)::int as f from p_tenders where buyer = $id', {'id': who})[0],
            'abroad': S.ask(f'''select notice_id, day, title, cpv, company_name, company_country, size, eur, value_check, bids, url
                from p_wins_abroad where buyer = $id and {r} order by day desc, notice_id limit 200''', a),
            'home': S.ask(f'''select notice_id, day, t.cpv, c.label, bids, eur from p_tenders t left join p_cpv c on c.cpv = t.cpv
                where buyer = $id and not t.abroad and {r.replace('cpv between', 't.cpv between')} order by day desc, notice_id limit 200''', a),
            'open': S.ask('''select notice_id, title, headline, deadline, languages, eur, url, cpv from p_open where buyer = $id
                and deadline >= current_date order by deadline limit 50''', {'id': who})}


def open_now(q):
    stem = q['stem']
    rows = S.ask(f'''{RANKED} select o.notice_id, o.title, o.headline, o.buyer, o.buyer_name, o.country, o.town, o.deadline, o.languages, o.eur, o.url,
        r.n, r.f, r.score, count(*) over () as total from p_open o left join r on r.buyer = o.buyer
        where o.{RANGE} and o.deadline >= current_date
        order by coalesce(r.f, 0) > 0 desc, r.score desc nulls last, o.deadline limit 100''', {'stem': stem, 'prior': S.prior})
    return {'line': S.line(stem), 'rows': rows, 'as_of': S.about['facts'][0]['open_as_of']}


def won(q):
    rows = S.ask('''select w.*, b.name as buyer_name, b.country, b.town, count(*) over () as total from p_wins_abroad w join p_buyers b on b.id = w.buyer
        where company_country = $home order by day desc, notice_id limit 300''', {'home': q['from']})
    return {'rows': rows}


def find(q):
    words = plain(q.get('q', '')).split()[:8]
    if not words or len(''.join(words)) < 3:
        return []
    where = ' and '.join(f'contains(plain, $w{i})' for i in range(len(words)))
    return S.ask(f'''select b.id, b.name, b.town, b.country, count(*) as n, sum(abroad::int)::int as f from p_buyers b join p_tenders t on t.buyer = b.id
        where {where} group by all order by n desc limit 12''', {f'w{i}': w for i, w in enumerate(words)})


API = {'lines': lambda q: S.lines_like(q.get('q', '')), 'buyers': buyers, 'buyer': buyer, 'open': open_now, 'won': won, 'find': find, 'about': lambda q: S.about,
       'state': lambda q: {'ready': S is not None}}


class Web(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        if u.path.startswith('/api/'):
            job = API.get(u.path[5:])
            try:
                if not job:
                    raise KeyError('No such page.')
                body, code = job({k: v[0] for k, v in parse_qs(u.query).items()}), 200
            except (KeyError, ValueError) as e:
                body, code = {'error': str(e.args[0] if e.args else e)}, 404
            except duckdb.Error as e:
                print(e, file=sys.stderr)
                body, code = {'error': 'That could not be read.'}, 400
            return self.send(json.dumps(body, default=str, ensure_ascii=False).encode(), 'application/json; charset=utf-8', code)
        path = APP / ('page.html' if u.path == '/' else u.path.lstrip('/'))
        if not path.resolve().is_relative_to(APP) or not path.is_file():
            return self.send(b'Not found', 'text/plain', 404)
        self.send(path.read_bytes(), mimetypes.guess_type(path.name)[0] or 'application/octet-stream')

    def send(self, body, kind, code=200):
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def serve(port=PORT):
    global S
    S = Store()
    return ThreadingHTTPServer(('127.0.0.1', port), Web)


if __name__ == '__main__':
    web = serve()
    print(f'EU Buyers: http://127.0.0.1:{PORT}', flush=True)
    try:
        web.serve_forever()
    except KeyboardInterrupt:
        pass
