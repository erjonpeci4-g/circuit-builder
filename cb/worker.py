"""Runs inside the simulator container. Reads one JSON job per line, answers with one JSON result per line."""
import json
import os
import sys
from multiprocessing import Pool

from .grade import curve_bench, grade
from . import sim
from .parts import parse
from .tune import glance, screen, try_design


def curves(netlist, task):
    parts, b = parse(netlist), curve_bench(task)
    pts = {}
    for name, r in (('ngspice', sim.ngspice(parts, task, b)[0]), ('xyce', sim.xyce(parts, task, b))):
        if r is None:
            continue
        x = r['x']
        keep = range(len(x)) if len(x) <= 600 else sorted({int(i * (len(x) - 1) / 599) for i in range(600)})
        col = {k: [complex(r[k][i]) for i in keep] for k in r if k != 'x'}
        pts[name] = {'x': [float(x[i]) for i in keep], **{k: [[v.real, v.imag] for v in vs] if b['kind'] == 'ac' else [v.real for v in vs] for k, vs in col.items()}}
    return {'bench': b, **pts}


def do(line):
    job = json.loads(line)
    try:
        op = job['op']
        if op == 'try':
            r = try_design(job['netlist'], job['task'], job['tuned'], job.get('seed', 0))
        elif op == 'glance':
            r = glance(job['netlist'], job['task'])
        elif op == 'screen':
            r = screen(job['netlist'], job['task'])
        elif op == 'grade':
            r = grade(job['netlist'], job['task'])
        elif op == 'curves':
            r = curves(job['netlist'], job['task'])
        else:
            raise ValueError(op)
    except Exception as e:  # one bad job must not stop the others
        r = {'error': f'{type(e).__name__}: {e}'}
    return json.dumps({'id': job['id'], **r})


if __name__ == '__main__':
    with Pool(int(os.environ.get('CB_WORKERS', '3'))) as pool:
        for out in pool.imap_unordered(do, sys.stdin):
            print(out, flush=True)
