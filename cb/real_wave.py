"""The gain checks treat every signal as infinitely small. This sends a real sine wave through every saved design that
passes them and compares the size that comes out.   sh sim.sh cb.real_wave   (inside the simulator container)
"""
import json
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from . import sim
from .custom import ready
from .grade import tasks
from .parts import parse

OUT = 0.5  # volts of output, at every frequency where the request asks for a signal to come through


def one(job):
    task, net, where = job
    parts, rows = parse(net), []
    for c in task['checks']:
        if c['m'] != 'gain' or c['min'] is None or c['f'] < 5:
            continue
        b = task['benches'][c['bench']]
        small = sim.ngspice(parts, task, {**b, 'f': [c['f']]})[0]
        want = abs(small['out'][0])
        amp, f = OUT / want, c['f']
        wave = {p: {'kind': 'sine', 'amp': amp * a, 'f': f} for p, a in b['ac'].items()}
        settle = max(4 / f, 0.2)
        r = sim.ngspice(parts, task, {'kind': 'tran', 'stop': settle + 4 / f, 'step': 1 / f / 100, 'wave': wave, 'watch': []}, timeout=200)[0]
        if r is None:
            rows.append((c['f'], None))
            continue
        v = r['out'][r['x'] > settle]
        rows.append((c['f'], float((v.max() - v.min()) / 2 / OUT)))
    return task['id'], net, where, rows


if __name__ == '__main__':
    T = {**tasks(), **{t['id']: t for t in ready()}}
    jobs = {}
    for f in sorted(Path('results/regraded').glob('*/*.json')):
        r = json.loads(f.read_text())
        for k, v in r['final'].items():
            if v['grade']['passed'] and any(p.kind in 'UQD' for p in parse(v['netlist'])) and T[r['task']]['benches'][0]['kind'] == 'ac':
                jobs.setdefault((r['task'], v['netlist']), []).append(f'{f.parent.name} #{r["run"]} {k}')
    jobs = [(T[t], t_net, w) for (t, t_net), w in jobs.items()] + [(t, t['reference'], ['reference']) for t in tasks().values() if t['benches'][0]['kind'] == 'ac' and 'U' in t['reference']]
    with Pool(3) as pool:
        out = pool.map(one, jobs, chunksize=1)
    bad = [o for o in out if any(x is None or abs(x - 1) > 0.05 for _, x in o[3])]
    print(len(out), 'designs,', len(bad), 'differ by more than 5% for a real wave')
    for t, n, w, rows in bad:
        print(t, n.replace('\n', '; '), rows, w)
    Path('results/real_wave.json').write_text(json.dumps({'output_volts': OUT, 'designs': len(out), 'differ': [{'task': t, 'netlist': n, 'where': w, 'size_against_small_signal': r} for t, n, w, r in bad]}, indent=1))
