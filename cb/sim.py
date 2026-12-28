"""Runs ngspice and Xyce and reads what they wrote. Both run inside the circuit-builder-sim container."""
import csv
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np

from . import deck

SCRATCH = '/dev/shm' if os.path.isdir('/dev/shm') else None


def read_raw(path):
    """ngspice binary raw file -> (names, array of rows)."""
    data = path.read_bytes()
    head, _, body = data.partition(b'Binary:\n')
    lines = head.decode('latin1').splitlines()
    info = dict(l.split(':', 1) for l in lines if ':' in l and not l.startswith('\t'))
    n, rows = int(info['No. Variables']), int(info['No. Points'])
    names = [l.split('\t')[2].lower() for l in lines if l.startswith('\t')]
    kind = complex if 'complex' in info['Flags'] else float
    return names, np.frombuffer(body, kind, n * rows).reshape(rows, n)


def _pack(bench, names, rows, wanted):
    out = {'x': rows[:, 0].real if bench['kind'] != 'ac' else np.abs(rows[:, 0])}
    for (n, kind), col in zip(wanted, range(1, rows.shape[1])):
        out[n] = rows[:, col]
    return out


def ngspice(parts, task, bench, samples=({},), timeout=60):
    """Every sample is a set of part values. Returns one result per sample, None where the simulation failed."""
    d = Path(tempfile.mkdtemp(prefix='ng', dir=SCRATCH))
    try:
        (d / 'a.cir').write_text(deck.ngspice(parts, task, bench, samples))
        try:
            subprocess.run(['ngspice', '-b', 'a.cir'], cwd=d, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            pass
        wanted, runs, out = deck.watched(task, bench), len(bench.get('f', [0])), []
        for i in range(len(samples)):
            try:
                rows = np.vstack([read_raw(d / f's{i}_{j}.raw')[1] for j in range(runs)])
                ok = np.isfinite(rows).all() and len(rows) and (bench['kind'] != 'tran' or rows[-1, 0] >= bench['stop'] * 0.999)
                out.append(_pack(bench, None, rows, wanted) if ok else None)
            except (OSError, ValueError, KeyError):
                out.append(None)
        return out
    finally:
        shutil.rmtree(d, ignore_errors=True)


def xyce(parts, task, bench, vary=None, timeout=60, exe='Xyce'):
    d = Path(tempfile.mkdtemp(prefix='xy', dir=SCRATCH))
    try:
        (d / 'a.cir').write_text(deck.xyce(parts, task, bench, vary))
        try:
            p = subprocess.run([exe, 'a.cir'], cwd=d, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None
        if p.returncode or not (d / 'out.csv').exists():
            if os.environ.get('CB_DEBUG'):
                print(p.stdout[-3000:], p.stderr[-2000:], (d / 'a.cir').read_text())
            return None
        with open(d / 'out.csv') as f:
            rows = list(csv.reader(f))
        table = np.array([[float(x) for x in r] for r in rows[1:]])
        if not len(table) or not np.isfinite(table).all():
            return None
        head = [h.upper() for h in rows[0]]
        out, wanted = {}, deck.watched(task, bench)
        if bench['kind'] == 'ac':
            out['x'] = table[:, 0]
            for i, (n, _) in enumerate(wanted):
                out[n] = table[:, 1 + 2 * i] + 1j * table[:, 2 + 2 * i]
        elif bench['kind'] == 'tran':
            out['x'] = table[:, 0]
            for i, (n, _) in enumerate(wanted):
                out[n] = table[:, 1 + i]
        else:
            s = bench['sweep']
            first = len(head) - len(wanted)
            out['x'] = s['from'] + s['step'] * np.arange(len(table))
            for i, (n, _) in enumerate(wanted):
                out[n] = table[:, first + i]
        return out
    finally:
        shutil.rmtree(d, ignore_errors=True)
