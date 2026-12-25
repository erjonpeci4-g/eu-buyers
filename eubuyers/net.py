"""Polite downloads: one place for pacing, retries and resuming. No keys, no personal details in the headers."""
import json
import random
import socket
import threading
import time
import urllib.error
import urllib.request

AGENT = 'public-data-research/1.0'
_real = socket.getaddrinfo
socket.getaddrinfo = lambda h, p, f=0, *a, **k: _real(h, p, socket.AF_INET, *a, **k)  # IPv6 hangs on some networks


class SourceDown(Exception):
    """The source did not answer properly after several tries. The caller skips this part and goes on."""


class Pace:
    """Keeps at least `gap` seconds between the starts of two requests, across threads."""

    def __init__(self, gap):
        self.gap, self.next, self.lock = gap, 0.0, threading.Lock()

    def wait(self):
        with self.lock:
            now = time.monotonic()
            start = max(now, self.next)
            self.next = start + self.gap
        time.sleep(max(0, start - now))


API = Pace(1.0)       # TED search API: no stated limit, so one a second
NOTICE = Pace(0.65)   # single notices: TED allows 600 in 6 minutes, this stays under it


def get(url, body=None, headers=None, pace=None, tries=6, timeout=90):
    """Returns the exact bytes. Waits longer after each failure; 4xx other than 429 is not retried."""
    head = {'User-Agent': AGENT, **(headers or {})}
    if body is not None:
        body, head['Content-Type'] = json.dumps(body).encode(), 'application/json'
    for n in range(tries):
        if pace:
            pace.wait()
        try:
            with urllib.request.urlopen(urllib.request.Request(url, body, head), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            text = e.read()[:300]
            if e.code != 429 and e.code < 500:
                raise SourceDown(f'{url} answered {e.code}: {text!r}') from e
            why = f'{e.code} {text!r}'
            wait = float(e.headers.get('Retry-After') or 0)
        except (OSError, TimeoutError) as e:
            why, wait = repr(e), 0
        if n < tries - 1:
            time.sleep(max(wait, min(60, 2 ** n + random.random())))
    raise SourceDown(f'{url} failed {tries} times, last: {why}')


def download(url, path, timeout=60, tries=8):
    """Large file: resumes a half-finished download, then moves it into place."""
    part = path.with_suffix(path.suffix + '.part')
    path.parent.mkdir(parents=True, exist_ok=True)
    for n in range(tries):
        have = part.stat().st_size if part.exists() else 0
        try:
            req = urllib.request.Request(url, headers={'User-Agent': AGENT, 'Range': f'bytes={have}-'})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                if r.status == 200:
                    have = 0
                    size = int(r.headers.get('Content-Length') or 0)
                else:
                    size = int(r.headers['Content-Range'].rsplit('/', 1)[1])
                with open(part, 'ab' if have else 'wb') as f:
                    while chunk := r.read(1 << 18):
                        f.write(chunk)
            if not size or part.stat().st_size == size:  # some servers send no size; a cut-off chunked answer raises
                return part.replace(path)
        except urllib.error.HTTPError as e:
            if e.code < 500 and e.code not in (416, 429):
                raise SourceDown(f'{url} answered {e.code}') from e
            if e.code == 416:
                part.unlink(missing_ok=True)
        except OSError:
            pass
        time.sleep(min(30, 2 ** n))
    raise SourceDown(f'{url} did not finish')
