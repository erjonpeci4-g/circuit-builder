"""From a request to everything the app shows: the design, its curves in both simulators, and the board."""
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from .client import HERE
from .propose import netlist
from .parts import parse, rounded, text


def record(b, task, first_answer, final, rounds):
    """final: {'netlist', 'grade'}. Adds the curves of the model's first answer, so the page can show before and after."""
    r = {'id': task['id'], 'title': task['title'], 'story': task['story'], 'group': task['group'], 'kind': task['kind'], 'ports': task['ports'], 'supply': task['supply'],
         'given': task['given'], 'checks': task['checks'], 'netlist': final['netlist'], 'grade': final['grade'], 'rounds': rounds}
    raw = netlist(first_answer)
    first = {'netlist': raw, 'grade': b.get(b.send('grade', netlist=clean(raw), task=task))}
    if first['grade'].get('netlist'):
        first['curves'] = b.get(b.send('curves', netlist=first['grade']['netlist'], task=task))
        first['curves'].pop('xyce', None)
    r['first'] = first
    if final['grade'].get('netlist'):
        r['curves'] = b.get(b.send('curves', netlist=final['grade']['netlist'], task=task))
    return r


def clean(raw):
    """The model's own values, rounded to the nearest buyable ones."""
    try:
        return text(rounded(parse(raw)))
    except ValueError:
        return raw


def boards(jobs, out):
    """Lays out boards in the KiCad container. jobs: [{'name', 'title', 'netlist', 'ports'}], out inside the project."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    f = out / 'jobs.json'
    f.write_text(json.dumps(jobs), encoding='utf-8')
    rel = out.resolve().relative_to(HERE).as_posix()
    subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--memory', '2g', '--cpus', '2', '--user', '0', '-e', 'HOME=/tmp', '-e', 'PYTHONDONTWRITEBYTECODE=1',
                    '-e', 'KICAD10_3DMODEL_DIR=/work/docker/models3d', '-v', f'{HERE}:/work', '-w', '/work', 'kicad/kicad:10.0.9',
                    'python3', '-m', 'cb.board', f'{rel}/jobs.json', rel], capture_output=True)
    return {j['name']: json.loads((out / j['name'] / 'board.json').read_text()) if (out / j['name'] / 'board.json').exists() else {'ok': False, 'why': 'the layout program stopped'} for j in jobs}


def pack(folder, name, target):
    """Puts a finished board where the app can show it: one picture, both copper layers, and a zip for a board maker."""
    folder, target = Path(folder), Path(target)
    target.mkdir(parents=True, exist_ok=True)
    for f in ('board.png', 'front.svg', 'back.svg'):
        if (folder / f).exists():
            shutil.copy(folder / f, target / f'{name}-{f}')
    with zipfile.ZipFile(target / f'{name}-board.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(folder / f'{folder.name}.kicad_pcb', f'{name}.kicad_pcb')
        for f in sorted((folder / 'manufacturing').iterdir()):
            z.write(f, f'manufacturing/{f.name}')


if __name__ == '__main__':
    sys.exit('used by app.py and cb/library.py')
