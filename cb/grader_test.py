"""Tests the grader itself: known-good designs must pass, wrong and cheating ones must fail.
python -m cb.grader_test   -> results/grader.json
"""
import json
from dataclasses import replace

from .custom import ready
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
    # Designs that passed the first scoring and should not have. Found after the sealed test, 29 December 2026.
    ('p09', 'copies the signal upside down', 'R1 in m 1.5meg\nR2 m out 1.5meg\nU1 0 m out OPAMP'),
    ('p16', 'boosts 28 times instead of 10 a little further up', 'U1 in fb out OPAMP\nR1 fb 0 200k\nR2 out fb 3k\nR3 fb 0 200k\nC99 0 fb 47n'),
    ('p09', 'copies the signal upside down', 'R1 in m 1.3meg\nR2 m out 1.3meg\nU1 0 m out OPAMP'),
    ('p16', 'boosts 28 times instead of 10 a little further up', 'R1 in m 680\nC1 m 0 120n\nR2 out m 470\nC2 m 0 180n\nU1 in m out OPAMP'),
    ('p06', 'lets fast signals back in above 40 kHz', 'R1 in 2 16\nR2 2 3 750\nR3 2 out 130\nC1 0 2 6.8u\nR4 3 2 12\nC3 0 out 470n\nC2 out in 100n'),
    ('p16', 'boosts 28 times instead of 10 a little further up', 'R1 in fb 4.3k\nC1 in 0 470p\nR2 fb out 4.3k\nU1 0 fb out OPAMP\nC99 in fb 33n'),
    ('low-300', 'lets fast signals back in', 'R1 in a 180\nC1 a 0 2.2u\nR2 in b 560k\nC2 b 0 120n\nU1 b out out OPAMP\nR99 a b 1.5k\nC99 in b 27n'),
    ('s05', 'lets very slow signals back in', 'R1 in a 3.3k\nR2 a p 2k\nC1 a out 15u\nR3 p 0 6.8k\nU1 p out out OPAMP\nC99 in p 120n'),
    ('s13', 'has no memory: a capacitor fakes it at one speed', 'R1 vcc r 20k\nR2 r 0 20k\nR3 r 0 8.2meg\nU1 r in out OPAMP\nC99 in r 100n'),
    ('s02', 'uses an op-amp that has no power supply', 'U1 in out out OPAMP\nR1 in out 10\nC1 out 0 3.3u'),
    ('s05', 'lets very slow signals back in', 'R1 in a 160\nR2 a out 82k\nC1 out b 150n\nR3 b 0 560\nC99 in b 2.2u'),
    ('s06', 'pushes 24 mA or more into a pin made for 0.5 mA', 'R1 in b 330\nQ1 vcc b out PNP\nR99 0 out 470'),
    ('s06', 'pushes 24 mA or more into a pin made for 0.5 mA', 'R1 in b 150\nQ1 vcc b out PNP\nR99 0 out 270'),
    ('s09', 'uses an op-amp that has no power supply', 'R1 in r1 18k\nR2 r1 out 4.3k\nD1 r1 in 1N4148\nC1 r1 0 82u\nU1 in r1 out OPAMP'),
    ('s09', 'uses an op-amp that has no power supply', 'C1 in r 100u\nR1 r 0 22k\nR2 r 0 7.5meg\nU1 in r out OPAMP'),
    ('s13', 'switches the wrong way round, and only at one speed', 'R1 vcc r 130k\nR2 r 0 130k\nR3 in r 3.9k\nR4 out r 15k\nU1 in r out OPAMP\nC1 r 0 82n'),
    ('s13', 'switches the wrong way round, and only at one speed', 'R1 in p 20\nR2 vcc p 33k\nR3 out p 160\nU1 in m out OPAMP\nR4 m p 5.1k\nC99 vcc m 22n'),
    ('s17', 'lets fast signals back in above 40 kHz', 'R1 in a 56k\nR2 a p 47k\nR3 p b 150k\nR4 b a 430\nC1 a out 560n\nC2 p 0 47p\nU1 p out out OPAMP\nR99 out in 300\nR5 out a 3.9k'),
    ('s17', 'lets fast signals back in above 40 kHz', 'R1 in a 430\nR2 a b 4.7k\nC1 a out 68u\nC2 b 0 390p\nU1 b out out OPAMP\nRF out b 11k\nR99 out in 18k\nR3 in a 12k'),
    ('low-1000', 'has a peak near 80 kHz that lets fast signals back in', 'R1 in a 270\nR2 a b 2.2meg\nC1 b 0 33p\nC2 a 0 560n\nU1 b out out OPAMP\nC99 out a 1u'),
    ('low-3000', 'makes 6.5 kHz five times louder, between two measured points', 'C1 in a 3.3u\nR1 a out 10\nR2 in b 24\nC2 b 0 3.3u\nC3 out vcc 39u\nU1 b out out OPAMP'),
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
    every = {**T, **{t['id']: t for t in ready()}}
    for i, why, n in CHEATS:
        jobs.append((n, every[i]))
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
