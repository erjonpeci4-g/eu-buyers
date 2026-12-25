"""The whole pipeline in one command: fetch, clean, match, model and test, publish.

python pipeline.py                         picks up what is new since the last run
python pipeline.py --refill 2024-03-01 2024-03-31     fetches those days again
python pipeline.py --no-fetch              works with what is already in lake/raw

A source that does not answer is reported and skipped: the rest runs on the copies already here.
A failed data test stops everything after it, so the app keeps the last good data.
The first run takes several hours, because TED is asked about once a second.
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import time

from eubuyers.paths import DATA, HERE, LAKE

START = dt.date(2023, 10, 2)  # first publication day with winners in the new format


def fetch(say, refill):
    from eubuyers import net
    from eubuyers.fetch import reference, ted_api, ted_csv, ted_xml
    down = []

    def attempt(name, job):
        try:
            job()
        except (net.SourceDown, OSError) as e:
            down.append(name)
            say(f'NOT REACHED {name}: {e}. Going on with the copy from the last run.')

    for y in range(2018, 2024):
        attempt(f'TED CSV {y}', lambda: ted_csv.fetch(y))
    if refill:
        failed = ted_api.fetch_range('results', *refill, again=True, log=say)[1]
    else:
        failed = ted_api.fetch_range('results', START, dt.date.today(), log=say)[1]
    down += [f'TED results {d}' for d in failed]
    attempt('open tenders', lambda: ted_api.fetch_day('open', dt.date.today()))
    attempt('exchange rates', reference.rates)
    attempt('CPV names', reference.cpv)
    for y in range(START.year, dt.date.today().year + 1):
        down += [f'notice {n}' for n in ted_xml.fetch_year(y, log=say)[1]]
    return down


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('--no-fetch', action='store_true')
    a.add_argument('--refill', nargs=2, type=dt.date.fromisoformat, metavar=('FROM', 'TO'))
    a = a.parse_args()
    from eubuyers import clean, export
    from eubuyers.match import build
    t0, report = time.time(), {'started': dt.datetime.now().isoformat(timespec='seconds'), 'seconds': {}}
    say = lambda s: print(f'{time.time() - t0:7.0f}s  {s}', flush=True)

    def step(name, job):
        t = time.time()
        got = job()
        report['seconds'][name] = round(time.time() - t)
        say(f'{name} done in {time.time() - t:.0f}s')
        return got

    report['not_reached'] = [] if a.no_fetch else step('fetch', lambda: fetch(say, a.refill))
    report['cleaned'] = dict(zip(('days', 'notices'), step('clean', lambda: clean.run(log=say))))
    for side in ('buyers', 'wins'):
        step(f'match {side}', lambda: build.run(side, say))

    def models():
        env = dict(os.environ, EUBUYERS_LAKE=LAKE.as_posix())
        dbt = str(next(p for p in (HERE / '.venv/Scripts/dbt.exe', HERE / '.venv/bin/dbt') if p.exists()))
        done = subprocess.run([dbt, 'build', '--project-dir', 'dbt', '--profiles-dir', 'dbt'], cwd=HERE, env=env)
        if done.returncode:
            sys.exit('A data test failed, so nothing was published. The app still shows the last good data. See the lines above.')

    step('models and tests', models)
    report['published'] = step('publish', export.run)
    (DATA / 'last_run.json').write_text(json.dumps(report, indent=1, default=str), encoding='utf-8')
    say(f"finished. Not reached: {report['not_reached'] or 'nothing'}")


if __name__ == '__main__':
    main()
