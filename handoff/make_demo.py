"""Real answers of the app, saved for a demo that replays them.  python handoff/make_demo.py"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import app
app.S = app.Store()
read = lambda n: json.loads((HERE.parent / 'data' / f'{n}.json').read_text(encoding='utf-8'))
out = {'note': 'Real answers of the app and real measurements, 2026-12-25. Misses are included.', 'from': 'XK', 'lines': {}}
for stem in ('48', '7934', '331'):
    r = app.buyers({'stem': stem, 'from': 'XK'})
    r['rows'] = r['rows'][:12]
    o = app.open_now({'stem': stem, 'from': 'XK'})
    o['rows'] = o['rows'][:8]
    first = next(b for b in r['rows'] if b['n'] >= 10)
    out['lines'][stem] = {'buyers': r, 'open': o, 'buyer': app.buyer({'id': str(first['buyer']), 'stem': stem, 'from': 'XK'})}
out['won_from_kosovo'] = app.won({'from': 'XK'})
out['backtest'], out['finding'] = read('backtest'), read('finding')
m = read('matching_test')
out['matching_test'] = m
(HERE / 'demo.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print((HERE / 'demo.json').stat().st_size)
