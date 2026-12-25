"""Sets everything up and opens EU Buyers. Run it again any time; only the first start is slow.

python start.py

First start: installs one Python package (DuckDB, 16 MB on Windows, up to 38 MB elsewhere) in this folder, then opens the page.
The data is already in the folder, so it works without internet after that.
"""
import subprocess, sys, threading, time, urllib.request, venv, webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV = HERE / '.venv-app'
PY = ENV / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
URL = 'http://127.0.0.1:8031'


def ready():
    try:
        return b'ready' in urllib.request.urlopen(URL + '/api/state', timeout=3).read()
    except OSError:
        return False


def packages():
    done, wanted = ENV / 'installed.txt', (HERE / 'requirements.txt').read_text()
    if PY.exists() and done.exists() and done.read_text() == wanted:
        return
    print('Installing DuckDB (only the first time)...')
    if not PY.exists():
        venv.create(ENV, with_pip=True)
    subprocess.run([PY, '-m', 'pip', 'install', '-q', '--disable-pip-version-check', '-r', HERE / 'requirements.txt'], check=True)
    done.write_text(wanted)


def open_page():
    for _ in range(120):
        if ready():
            print(f'Ready: {URL}  (press Ctrl+C here to stop)')
            return '--no-browser' in sys.argv or webbrowser.open(URL)
        time.sleep(0.5)


if __name__ == '__main__':
    if sys.version_info < (3, 11):
        sys.exit('This needs Python 3.11 or newer: https://www.python.org/downloads')
    if ready():
        print(f'Already running: {URL}')
        webbrowser.open(URL)
        sys.exit()
    try:
        packages()
        threading.Thread(target=open_page, daemon=True).start()
        subprocess.run([PY, '-X', 'utf8', HERE / 'app.py'], cwd=HERE)
    except subprocess.CalledProcessError as e:
        sys.exit(f'This step failed: {" ".join(map(str, e.cmd))}. Check your internet connection and run this again.')
    except KeyboardInterrupt:
        pass
