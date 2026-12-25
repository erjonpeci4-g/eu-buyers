"""Small reference files: ECB exchange rates (daily, since 1999) and the official CPV names.

python -m eubuyers.fetch.reference
"""
import time
import urllib.parse

from .. import net
from ..paths import RAW

ECB = 'https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip'
SPARQL = 'https://publications.europa.eu/webapi/rdf/sparql'
CPV = '''SELECT ?c ?label WHERE { ?c <http://www.w3.org/2004/02/skos/core#inScheme> <http://data.europa.eu/cpv/cpv> .
?c <http://www.w3.org/2004/02/skos/core#prefLabel> ?label . FILTER(lang(?label) = "en") } LIMIT 10000'''


def rates(max_age_hours=20):
    path = RAW / 'ecb/eurofxref-hist.zip'
    if path.exists() and time.time() - path.stat().st_mtime < max_age_hours * 3600:
        return False
    net.download(ECB, path)
    return True


def cpv():
    path = RAW / 'cpv/cpv_en.csv'
    if path.exists():
        return False
    q = urllib.parse.urlencode({'query': CPV, 'format': 'text/csv'})
    rows = net.get(f'{SPARQL}?{q}', pace=net.API).decode().splitlines()[1:]
    if len(rows) < 9000:
        raise net.SourceDown(f'only {len(rows)} CPV names, expected about 9,454')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('uri,label\n' + '\n'.join(rows), encoding='utf-8')
    return True


if __name__ == '__main__':
    print('rates', rates())
    print('cpv', cpv())
