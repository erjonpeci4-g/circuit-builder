"""Before anything else: do both simulators give the answers a textbook gives?   python -m cb.textbook"""
import json
import math
import sys

import numpy as np

from . import deck, sim
from .parts import parse

AC = lambda *f: {'kind': 'ac', 'f': list(f)}
PM5 = {'vcc': 5, 'vee': -5}
EXE = sys.argv[1] if len(sys.argv) > 1 else 'Xyce'


def db(z):
    return 20 * math.log10(abs(z))


def closed(beta, f):
    """Gain of an op-amp with feedback fraction beta: A / (1 + A beta), A falling with frequency as in the model."""
    pole = deck.GBW / deck.AOL
    a = deck.AOL / (1 + 1j * f / pole)
    return a / (1 + a * beta)


def cases():
    rc = parse('R1 in out 1k\nC1 out 0 100n')
    t = {'ports': ['in']}
    f0 = 1 / (2 * math.pi * 1e3 * 1e-7)
    for f in (100.0, f0, 10000.0):
        yield f'RC low-pass gain at {f:.0f} Hz', 'dB', rc, t, AC(f), lambda r: db(r['out'][0]), db(1 / (1 + 1j * f / f0)), 0.001
    yield 'RC low-pass phase at its corner', 'degrees', rc, t, AC(f0), lambda r: math.degrees(np.angle(r['out'][0])), -45.0, 0.01
    step = {'kind': 'tran', 'step': 2e-7, 'stop': 3e-4, 'wave': {'in': {'kind': 'step', 'v0': 0, 'v1': 1, 't0': 0, 'rise': 1e-9}}}
    yield 'RC charging after one time constant', 'V', rc, t, step, lambda r: float(np.interp(1e-4, r['x'], r['out'])), 1 - math.exp(-1), 0.001
    div = parse('R1 vcc out 20k\nR2 out 0 10k')
    t5 = {'ports': ['vcc'], 'supply': {'vcc': 5}}
    dc = {'kind': 'dc', 'sweep': {'port': 'vcc', 'from': 5, 'to': 5, 'step': 1}}
    yield 'Divider 20k / 10k from 5 V', 'V', div, t5, dc, lambda r: r['out'][0], 5 / 3, 1e-6
    yield 'Divider supply current', 'mA', div, t5, dc, lambda r: -1000 * r['VS_vcc'][0], 5 / 30, 1e-6
    amp = parse('U1 in fb out OPAMP\nR1 fb 0 1k\nR2 out fb 19k')
    ta = {'ports': ['in', 'vcc', 'vee'], 'supply': PM5}
    loop = 1 / (1 / deck.ROUT + 1 / 20e3) / deck.ROUT / 20  # the output resistance forms a divider with the feedback chain
    for f in (100.0, 55000.0):
        yield f'Op-amp, gain of 20, at {f:.0f} Hz', 'dB', amp, ta, AC(f), lambda r: db(r['out'][0]), db(closed(loop, f) * loop * 20), 0.01
    ce = parse('Q1 out b 0 NPN\nR1 vcc out 4.7k\nR2 in b 100k')
    # hand analysis: base current from the simulator-free equation Vbe = n Vt ln(Ic/Is), solved by iteration
    vt, ic = 1.380649e-23 * 300.15 / 1.602176634e-19, 1e-3
    for _ in range(200):
        vbe = vt * math.log(ic / 6.7e-15)
        ic = 200 * (1.2 - vbe) / (100e3)
    tc = {'ports': ['in', 'vcc'], 'supply': {'vcc': 9}, 'dc': {'in': 1.2}}
    yield 'Transistor stage output (hand formula ignores fine effects)', 'V', ce, tc, {**dc, 'sweep': {'port': 'in', 'from': 1.2, 'to': 1.2, 'step': 1}}, \
        lambda r: r['out'][0], 9 - 4700 * ic, 0.5


def main():
    rows, bad = [], 0
    for name, unit, parts, task, bench, read, truth, tol in cases():
        a, b = sim.ngspice(parts, task, bench)[0], sim.xyce(parts, task, bench, exe=EXE)
        va, vb = float(read(a)) if a else math.nan, float(read(b)) if b else math.nan
        ok = abs(va - truth) <= tol and abs(vb - truth) <= tol
        bad += not ok
        rows.append({'check': name, 'unit': unit, 'textbook': truth, 'ngspice': va, 'xyce': vb, 'allowed': tol, 'ok': ok})
        print(f'{"ok " if ok else "BAD"} {name:58s} {truth:12.6f} {va:12.6f} {vb:12.6f} {unit}')
    if EXE == 'Xyce':
        json.dump(rows, open('results/textbook.json', 'w'), indent=1)
    return bad


if __name__ == '__main__':
    sys.exit(main())
