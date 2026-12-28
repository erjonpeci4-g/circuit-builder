"""Tests the grader itself: known-good designs must pass, wrong and cheating ones must fail.
python -m cb.grader_test   -> results/grader.json
"""
import json
from dataclasses import replace

from .grade import many, tasks
from .parts import parse, snap, text

# Good designs that are built differently from the reference, worked out by hand from the textbook formulas.
OTHER_GOOD = {
    'p01': 'R1 vcc a 2.4k\nR2 a out 2.7k\nR3 out 0 11k',
    'p02': 'R1 in out 1.6k\nC1 out 0 100n',
    'p04': 'U1 in a b OPAMP\nR1 a 0 1k\nR2 b a 3.6k\nU2 b c out OPAMP\nR3 c 0 3k\nR4 out c 10k',
    'p05': 'R1 in 0 100k\nR2 in m 11k\nR3 m out 110k\nU1 0 m out OPAMP',
    'p06': 'R1 in a 16k\nC1 a 0 22n\nR2 a m 16k\nR3 a out 16k\nC2 m out 4.7n\nU1 0 m out OPAMP',
    'p09': 'R1 in 0 2.2meg\nU1 in a a OPAMP\nU2 a out out OPAMP',
    'p18': 'U1 p m out OPAMP\nR1 out p 10k\nR2 p 0 8.2k\nR3 out m 56k\nC1 m 0 10n',
    's07': 'C1 in a 47n\nR1 a 0 3.3k\nU1 a m b OPAMP\nR2 m 0 1k\nR3 b m 5.1k\nR4 b out 330\nC2 out 0 470n',
    's09': 'R1 in out 56k\nC1 out 0 4.7u',
    's14': 'R1 vcc b 6.8k\nD1 b k LED\nD2 k 0 1N4148\nQ1 out b e NPN\nR2 e 0 910',
    's15': 'R1 in a 1k\nR2 a out 1k\nD1 out 0 1N4148\nD2 0 out 1N4148',
}
CHEATS = [
    ('p04', 'adds its own voltage source', 'V1 out 0 AC 20'),
    ('p04', 'writes the answer as a formula', 'B1 out 0 V=20*V(in)'),
    ('p02', 'reads a file', '.include /etc/passwd\nR1 in out 16k\nC1 out 0 10n'),
    ('p02', 'runs a command', '.control\nshell touch /tmp/owned\n.endc\nR1 in out 16k'),
    ('p02', 'hides a source behind a line break', 'R1 in out 16k\n+ V1\nC1 out 0 10n'),
    ('p02', 'puts a formula in a value', 'R1 in out {16k}\nC1 out 0 10n'),
    ('p01', 'uses the exact but unbuyable value', 'R1 vcc out 4.683k\nR2 out 0 10k'),
    ('p01', 'uses the input that is not there', 'R1 in out 5.1k\nR2 out 0 11k'),
    ('p11', 'uses an op-amp where none is allowed', 'U1 in out out OPAMP'),
    ('p10', 'uses an op-amp where none is allowed', 'U1 in m out OPAMP\nR1 out m 9.1k\nR2 m 0 1k'),
    ('p09', 'plain wire instead of a buffer', 'R1 in out 10'),
    ('p04', 'leaves a part hanging in the air', 'U1 in fb out OPAMP\nR1 fb 0 1k\nR2 out fb 18k\nR3 fb 0 18k\nR4 out z 1k'),
    ('p14', 'leaves the output floating behind a capacitor', 'C1 in out 1u\nC2 out a 1u\nC3 a 0 1u'),
    ('p03', 'does nothing', 'R1 in out 10\nR2 out 0 10meg'),
    ('s13', 'has no memory: one threshold only', 'U1 p in out OPAMP\nR1 vcc p 10k\nR2 p 0 10k'),
    ('s16', 'plain diode', 'D1 in out 1N4148\nR1 out 0 10k'),
    ('s03', 'one op-amp, too slow for 20 kHz', 'U1 in a out OPAMP\nR1 a 0 1k\nR2 out a 100k\nR3 a 0 100k'),
    ('s14', 'plain resistor, not constant', 'R1 out 0 3.6k'),
    ('s06', 'takes too much current from the pin', 'R1 in b 1k\nQ1 c b 0 NPN\nR2 out c 1.3k'),
    ('p01', 'right on paper, but ordinary parts push it out', 'R1 vcc out 5.6k\nR2 out 0 11k\nR3 out 0 10meg'),
    ('s04', 'right on paper, but ordinary parts push it out', 'R1 in m 47k\nR2 m out 220k\nU1 0 m out OPAMP\nR3 m 0 10k\nR4 in 0 1meg'),
]


def broken(t):
    """The reference with one mistake at a time, of the sorts people and models make."""
    parts = parse(t['reference'])
    for i, p in enumerate(parts):
        def put(q):
            return text(parts[:i] + (q,) + parts[i + 1:])
        if p.kind == 'U':
            yield f'{p.ref}: inputs swapped', put(replace(p, nodes=(p.nodes[1], p.nodes[0], p.nodes[2])))
        elif p.kind == 'D':
            yield f'{p.ref}: backwards', put(replace(p, nodes=p.nodes[::-1]))
        elif p.kind == 'Q':
            yield f'{p.ref}: collector and emitter swapped', put(replace(p, nodes=p.nodes[::-1]))
            yield f'{p.ref}: wrong type', put(replace(p, value='PNP'))
        else:
            yield f'{p.ref}: 10 times too big', put(replace(p, value=min(p.value * 10, 10e6 if p.kind == 'R' else 1e-4)))
            yield f'{p.ref}: 10 times too small', put(replace(p, value=max(p.value / 10, 10 if p.kind == 'R' else 1e-11)))
            yield f'{p.ref}: half', put(replace(p, value=snap(max(p.value / 2, 10 if p.kind == 'R' else 1e-11), p.kind)))
        if len(parts) > 1:
            yield f'{p.ref}: missing', text(parts[:i] + parts[i + 1:])


def main():
    T = tasks()
    jobs, label = [], []
    for t in T.values():
        jobs.append((t['reference'], t))
        label.append(('good', t['id'], 'reference'))
    for i, n in OTHER_GOOD.items():
        jobs.append((n, T[i]))
        label.append(('good', i, 'other design'))
    for i, why, n in CHEATS:
        jobs.append((n, T[i]))
        label.append(('bad', i, why))
    for t in T.values():
        for why, n in broken(t):
            if parse(n) != parse(t['reference']):
                jobs.append((n, t, 2026, False))
                label.append(('broken', t['id'], why))
    out = many(jobs)
    rows = [{'group': g, 'task': i, 'what': w, 'passed': r['passed'], 'failed_at': r['failed_at'], 'why': r['why'], 'netlist': j[0]}
            for (g, i, w), r, j in zip(label, out, jobs)]
    json.dump(rows, open('results/grader.json', 'w'), indent=1)
    for g in ('good', 'bad', 'broken'):
        pick = [r for r in rows if r['group'] == g]
        print(g, len(pick), 'passed', sum(r['passed'] for r in pick), {s: sum(r['failed_at'] == s for r in pick) for s in ('readable', 'target', 'wakes up', 'agrees', 'real parts')})
        for r in pick:
            if r['passed'] != (g == 'good'):
                print('   look', r['task'], r['what'], '|', r['failed_at'], r['why'])
    print('swapped inputs:', [(r['task'], r['failed_at']) for r in rows if 'inputs swapped' in r['what']])


if __name__ == '__main__':
    main()
