"""Builds dist/circuit-builder.zip with only what someone needs to run the app.   python make_zip.py"""
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEEP = ['start.py', 'app.py', 'README.md', 'CREDITS.md', 'docker/sim.dockerfile', 'tasks/practice.json', 'tasks/sealed.json']
KEEP += [p.relative_to(HERE).as_posix() for d in ('app', 'cb', 'docker/models3d') for p in sorted((HERE / d).rglob('*')) if p.is_file() and '__pycache__' not in p.parts]

out = HERE / 'dist' / 'circuit-builder.zip'
out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    for f in KEEP:
        z.write(HERE / f, f'circuit-builder/{f}')
print(out, f'{out.stat().st_size / 1e6:.1f} MB, {len(KEEP)} files')
