"""Where everything lives. raw = untouched copies, clean = typed Parquet, publish = what the app reads."""
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
LAKE = Path(os.environ.get('EUBUYERS_LAKE', HERE / 'lake'))
RAW, CLEAN, MATCH, PUBLISH = LAKE / 'raw', LAKE / 'clean', LAKE / 'match', LAKE / 'publish'
WAREHOUSE = LAKE / 'warehouse.duckdb'
DATA = HERE / 'data'  # small files kept in Git: labels, rules, CPV names
