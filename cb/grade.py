"""The grader. A design passes only if every step passes:

1 readable   only allowed parts, buyable values, nothing floating or left over
2 target     every requirement is met in ngspice
3 wakes up   circuits with an op-amp reach their resting point from power-off (a small-signal run cannot see a
             circuit that latches or oscillates: it reports a perfect gain for an op-amp wired backwards)
4 agrees     Xyce meets the same requirements and its curve matches ngspice within the stated tolerance
5 real parts at least 95 of 100 copies built from ordinary parts (1% resistors, 5% capacitors...) still meet it

python -m cb.grade <task id> <netlist file>
"""
import json
import math
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

from . import deck, sim
from .measure import met, value
from .parts import BadCircuit, check, parse, text

COPIES, NEEDED = 100, 95
AGREE = {'gain': 0.1, 'phase': 1.0, 'dc': 0.005, 'tran': 0.01, 'freq': 0.01}


def tasks(which=('practice', 'sealed')):
    return {t['id']: t for w in which for t in json.loads(Path(f'tasks/{w}.json').read_text(encoding='utf-8'))}


def checks(task, results):
    out = []
    for c in task['checks']:
        v = value(c, results[c['bench']])
        out.append({'name': c['name'], 'unit': c['unit'], 'value': None if math.isnan(v) else v, 'min': c['min'], 'max': c['max'], 'ok': met(c, v)})
    return out


def same_points(b):
    """A sweep written out as a list of frequencies: asked for a sweep, ngspice and Xyce place their points differently."""
    if 'dec' not in b:
        return b
    n = round(b['dec'] * math.log10(b['f1'] / b['f0'])) + 1
    return {**b, 'f': [float(f'{f:.8g}') for f in np.geomspace(b['f0'], b['f1'], n)]}


def curve_bench(task):
    """What to draw and to compare between simulators: a whole curve, not only the points that are checked."""
    b = task['benches'][0]
    if b['kind'] == 'ac':
        lo, hi = max(min(b['f']) / 10, 0.1), min(max(b['f']) * 10, 1e6)
        # an explicit list of frequencies: asked for a sweep, ngspice and Xyce place their points differently
        return {**b, 'f': [float(f'{f:.6g}') for f in np.geomspace(lo, hi, 81)]}
    if b['kind'] == 'dc' and b['sweep']['from'] != b['sweep']['to']:
        s = b['sweep']
        return {**b, 'sweep': {**s, 'step': (s['to'] - s['from']) / 40}}
    if b['kind'] == 'dc':
        s = b['sweep']
        return {**b, 'sweep': {**s, 'from': 0, 'step': s['to'] / 40}}
    return b


def asked(task, r):
    """The quantity the request is about: a current in mA where it asks for one, else the output voltage. The voltage on
    a switched-off output is set by picoamp leaks that each simulator idealises differently, and means nothing."""
    c = task['checks'][0]
    if c['m'] == 'sense':
        return (r['ledk'] if 'ledk' in r else c['from_'] - r['leda']) / c['ohm'] * 1000
    if c['m'] == 'iload':
        return (c['from_'] - r['out']) / r['x'] * 1000
    return r['out']


def compare(task, bench, a, b):
    """Largest difference between two simulator curves, in the units of AGREE."""
    if a is None or b is None:
        return {'ok': False, 'why': 'a simulator failed'}
    if bench['kind'] == 'ac':
        ya, yb = a['out'], b['out']
        if len(ya) != len(yb):
            return {'ok': False, 'why': 'different number of points'}
        strong = np.abs(ya) > max(np.abs(ya).max() * 1e-3, 1e-9)
        if not strong.any():  # no output at all: both must say so
            return {'ok': bool(np.abs(yb).max() < 1e-6), 'gain_db': 0.0, 'phase_deg': 0.0}
        ratio = yb[strong] / ya[strong]
        g, p = float(np.abs(20 * np.log10(np.abs(ratio))).max()), float(np.abs(np.degrees(np.angle(ratio))).max())
        return {'ok': g <= AGREE['gain'] and p <= AGREE['phase'], 'gain_db': g, 'phase_deg': p}
    if bench['kind'] == 'dc':
        ya, yb = asked(task, a), asked(task, b)
        d = float(np.abs(ya - np.interp(a['x'], b['x'], yb)).max() / max(np.ptp(ya), 1.0))
        return {'ok': d <= AGREE['dc'], 'share_of_range': d}
    if any(c['m'] == 'freq' for c in task['checks']):
        c = next(c for c in task['checks'] if c['m'] == 'freq')
        fa, fb = value(c, a), value(c, b)
        d = abs(fa - fb) / fa if fa == fa and fb == fb else 1.0
        return {'ok': d <= AGREE['freq'], 'share_of_frequency': d}
    # A sharp edge may come 0.1% of the drawn time earlier or later, so each point is compared with the band the other
    # curve covers within that time.
    grid = np.linspace(0, bench['stop'], 4001)
    va, vb = np.interp(grid, a['x'], a['out']), np.interp(grid, b['x'], b['out'])
    near = np.lib.stride_tricks.sliding_window_view(np.pad(vb, 4, mode='edge'), 9)
    off = np.maximum(np.maximum(va - near.max(1), near.min(1) - va), 0)
    d = float(np.sqrt(np.mean(off ** 2)) / max(np.ptp(va), 0.05))
    return {'ok': d <= AGREE['tran'], 'share_of_swing': d}


def spread(parts, rng, n=COPIES):
    """n copies of a design, each with parts that differ from their label as real ones do."""
    out = []
    for _ in range(n):
        s = {}
        for p in parts:
            if p.kind in 'RC':
                s[p.ref, 'v'] = p.value * (1 + rng.uniform(-1, 1) * (0.01 if p.kind == 'R' else 0.05))
            elif p.kind == 'U':
                s[p.ref, 'cc'] = deck.CC / rng.uniform(0.7, 1.3)
                s[p.ref, 'vos'] = rng.uniform(-1.5e-3, 1.5e-3)
            elif p.kind == 'Q':
                s[p.ref, 'bf'] = math.exp(rng.uniform(math.log(100), math.log(300)))
            elif p.kind == 'D':
                s[p.ref, 'is'] = deck.DIODE_IS[p.value] * 2 ** rng.uniform(-1, 1)
        out.append(s)
    return out


def rest_point(parts, task, results):
    """Start from power-off and see whether the outputs settle where the steady-state answer says they should.

    Compared with the very answers the requirements were checked on: a steady-state sweep can walk along a balance
    point that a real circuit would fall off at once, like a pencil standing on its tip."""
    amps = [p.nodes[2] for p in parts if p.kind == 'U' and p.nodes[2] != 'out']
    stop = task.get('settle', 0.1)
    points = [({}, None)]
    for b, r in zip(task['benches'], results):
        if b['kind'] == 'dc' and b['sweep']['port'] == 'in' and r is not None:
            points += [({'in': float(x)}, float(y)) for x, y in zip(r['x'], r['out'])]
    port = next(p for p in ('vcc', *task['ports']) if p in task['ports'])
    level = task['supply'].get(port, 0)
    for at, expected in points:
        dc = {'kind': 'dc', 'sweep': {'port': port, 'from': level, 'to': level, 'step': 1}, 'watch': amps, 'dc_set': at}
        slow = {'kind': 'tran', 'stop': stop, 'step': stop / 1000, 'uic': True, 'watch': amps, 'dc_set': at}
        a, b = sim.ngspice(parts, task, dc)[0], sim.ngspice(parts, task, slow)[0]
        if a is None or b is None:
            return False, 'the simulator could not start it'
        goal = {n: a[n][0] for n in amps}
        goal['out'] = a['out'][0] if expected is None else expected
        for n, want in goal.items():
            off = float(np.abs(b[n][b['x'] > stop * 0.9] - want).max())
            if off > 0.05:
                return False, f'"{n}" should rest at {want:.2f} V but ends {off:.2f} V away: it latches, oscillates or is far too slow'
    return True, ''


def grade(netlist, task, seed=2026, full=True, exe='Xyce'):
    """Returns a dictionary with "passed", the step that failed, and every measured number."""
    rep = {'task': task['id'], 'passed': False, 'failed_at': None, 'why': ''}

    def fail(step, why):
        if not rep['failed_at']:
            rep.update(failed_at=step, why=why)

    try:
        parts = parse(netlist)
        only = task.get('only')
        if only and any(p.kind not in only for p in parts):
            raise BadCircuit(f'only these part types are allowed here: {", ".join(only)}')
        check(parts, task)
    except BadCircuit as e:
        fail('readable', str(e))
        return rep
    rep['netlist'] = text(parts)
    benches = [same_points(b) for b in task['benches']]
    ng = [sim.ngspice(parts, task, b)[0] for b in benches]
    rep['ngspice'] = checks(task, ng)
    for c in rep['ngspice']:
        if not c['ok']:
            shown = 'nothing measurable' if c['value'] is None else f'{c["value"]:.3g} {c["unit"]}'
            fail('target', f'{c["name"]}: got {shown}')
    if rep['failed_at'] and not full:
        return rep
    if any(p.kind == 'U' for p in parts) and not task.get('bistable'):
        ok, why = rest_point(parts, task, ng)
        rep['wakes_up'] = ok
        if not ok:
            fail('wakes up', why)
    xy = [sim.xyce(parts, task, b, exe=exe) for b in benches]
    rep['xyce'] = checks(task, xy)
    cb = curve_bench(task)
    ca, cx = (ng[0], xy[0]) if cb is task['benches'][0] else (sim.ngspice(parts, task, cb)[0], sim.xyce(parts, task, cb, exe=exe))
    rep['agreement'] = [compare(task, b, x, y) for b, x, y in zip([*task['benches'], cb], [*ng, ca], [*xy, cx])]
    if [c['ok'] for c in rep['xyce']] != [c['ok'] for c in rep['ngspice']] or not all(a['ok'] for a in rep['agreement']):
        fail('agrees', 'the two simulators do not give the same answer')
    samples = spread(parts, np.random.default_rng(seed))
    good = np.ones(len(samples), bool)
    runs = [sim.ngspice(parts, task, b, samples) for b in task['benches']]
    for i in range(len(samples)):
        good[i] = all(c['ok'] for c in checks(task, [r[i] for r in runs]))
    rep['copies_ok'] = int(good.sum())
    if good.sum() < NEEDED:
        fail('real parts', f'only {good.sum()} of {len(samples)} copies built from ordinary parts still work')
    rep['passed'] = rep['failed_at'] is None
    return rep


def _one(job):
    return grade(*job)


def many(jobs, workers=3):
    with Pool(workers) as pool:
        return pool.map(_one, jobs, chunksize=1)


if __name__ == '__main__':
    print(json.dumps(grade(Path(sys.argv[2]).read_text(), tasks()[sys.argv[1]]), indent=1))
