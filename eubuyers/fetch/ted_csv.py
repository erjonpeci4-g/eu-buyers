"""TED contract award notices 2018-2023 as CSV, published by DG GROW on data.europa.eu (CC BY 4.0).

python -m eubuyers.fetch.ted_csv 2018 2023
The API has no winner fields for the notice format used before eForms, so those years come from here.
"""
import sys

from .. import net
from ..paths import RAW

URL = 'https://data.europa.eu/api/hub/store/data/ted-contract-award-notices-{}.zip'


def file_for(year):
    return RAW / 'ted_csv' / f'can-{year}.zip'


def fetch(year, again=False):
    path = file_for(year)
    if path.exists() and not again:
        return False
    net.download(URL.format(year), path)
    return True


if __name__ == '__main__':
    for y in range(int(sys.argv[1]), int(sys.argv[2]) + 1):
        print(y, 'new' if fetch(y) else 'already here', flush=True)
