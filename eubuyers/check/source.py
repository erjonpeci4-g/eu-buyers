"""Do the contracts we call "abroad" say so at the source?  python -m eubuyers.check.source

Takes 100 random tenders counted as abroad (seed fixed), opens the full notice on TED and reads the winners' countries there.
Old notices (before eForms) are read from their own XML layout. Result: data/source_check.json.
"""
import json
import re

import duckdb

from .. import net
from ..countries import iso2
from ..fetch.ted_xml import URL
from ..notice_xml import parse
from ..paths import DATA, WAREHOUSE


def countries(raw):
    if b'NoticeResult' in raw:
        return {r['country'] for r in parse(raw)}
    text = raw.decode('utf-8', 'replace')
    blocks = re.findall(r'<(?:ADDRESS_CONTRACTOR|CONTRACTOR)[ >].*?</(?:ADDRESS_CONTRACTOR|CONTRACTOR)>', text, re.S)
    return {iso2(c) for b in blocks for c in re.findall(r'<(?:n\d+:)?COUNTRY VALUE="(\w+)"', b)}


def run(n=100):
    db = duckdb.connect(str(WAREHOUSE), read_only=True)
    rows = db.execute(f"""select t.notice_id, b.country, (select list(distinct company_country) from p_wins_abroad w where w.notice_id = t.notice_id)
        from p_tenders t join p_buyers b on b.id = t.buyer where t.abroad order by hash(t.notice_id || 'check') limit {n}""").fetchall()
    out = {'checked': 0, 'right': 0, 'not_readable': [], 'wrong': []}
    for notice, home, ours in rows:
        try:
            got = countries(net.get(URL.format(notice), pace=net.NOTICE)) - {None}
        except net.SourceDown:
            got = set()
        if not got:
            out['not_readable'].append(notice)
            continue
        out['checked'] += 1
        if set(ours) <= got:
            out['right'] += 1
        else:
            out['wrong'].append([notice, home, ours, sorted(got)])
    (DATA / 'source_check.json').write_text(json.dumps(out, indent=1))
    return out


if __name__ == '__main__':
    print(run())
