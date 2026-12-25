"""Builds dist/eu-buyers.zip with only what someone needs to run the app, the data included.  python make_zip.py"""
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
FILES = ['start.py', 'app.py', 'requirements.txt', 'README.md', 'PLAN.md', 'SKILLS.md', 'app/page.html',
         *[p.relative_to(HERE).as_posix() for d in ('app/data', 'app/fonts') for p in sorted((HERE / d).iterdir()) if p.suffix != '.part']]

out = HERE / 'dist' / 'eu-buyers.zip'
out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    for f in FILES:
        z.write(HERE / f, f'eu-buyers/{f}')
print(out, f'{out.stat().st_size / 2**20:.1f} MB')
