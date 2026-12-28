"""Repairs a circuit that is nearly right. The computer makes every small change of wiring it can think of, tunes each
one roughly, and tunes the most promising ones fully. No AI in this file, so its effect is also measured without AI.
"""
from itertools import combinations

from .parts import BadCircuit, Part, check, parse, rounded, text

START = {'R': 10e3, 'C': 10e-9}
CHANGES = ('two fixed points exchanged', 'op-amp inputs exchanged', 'diode turned round', 'other transistor type', 'one end moved', 'resistor and capacitor exchanged', 'one part added', 'one part removed')


def shape(parts):
    """The same for circuits that differ only in values, part names, inner point names and the order of lines."""
    label = {}
    for p in parts:
        for n in p.nodes:
            label.setdefault(n, n if n in ('0', 'in', 'in2', 'out', 'vcc', 'vee') else '')
    for _ in range(4):
        near = {n: [] for n in label}
        for p in parts:
            for i, n in enumerate(p.nodes):
                side = i if p.kind in 'DQU' else 0
                near[n].append((p.kind, str(p.value) if p.kind in 'DQU' else '', side, tuple(label[m] for j, m in enumerate(p.nodes) if j != i)))
        label = {n: l if l in ('0', 'in', 'in2', 'out', 'vcc', 'vee') else str(hash(tuple(sorted(near[n])))) for n, l in label.items()}
    return tuple(sorted((p.kind, str(p.value) if p.kind in 'DQU' else '', tuple(sorted(label[n] for n in p.nodes)) if p.kind in 'RC' else tuple(label[n] for n in p.nodes)) for p in parts))


def neighbours(netlist, task):
    """[(what was changed, netlist)] for every acceptable circuit one change away."""
    try:
        parts = rounded(parse(netlist))
    except BadCircuit:
        return []
    fixed = ['0', 'out', *task['ports']]
    nodes = list(dict.fromkeys([*fixed, *(n for p in parts for n in p.nodes)]))
    allowed, found = task.get('only', 'RCDQU'), []

    def swap(i, **new):
        p = parts[i]
        return parts[:i] + (Part(p.ref, new.get('kind', p.kind), tuple(new.get('nodes', p.nodes)), new.get('value', p.value)),) + parts[i + 1:]

    def renamed(q):  # a part keeps its name only while it keeps its kind
        used, out = set(), []
        for p in q:
            ref, k = p.ref, 1
            while ref[0] != p.kind or ref in used:
                ref, k = f'{p.kind}{k}', k + 1
            used.add(ref)
            out.append(Part(ref, *[p.kind, p.nodes, p.value]))
        return tuple(out)

    for a, b in combinations(fixed, 2):
        m = {a: b, b: a}
        found.append((CHANGES[0], tuple(Part(p.ref, p.kind, tuple(m.get(n, n) for n in p.nodes), p.value) if p.kind != 'U' or 'out' not in (a, b) else
                                        Part(p.ref, p.kind, (*(m.get(n, n) for n in p.nodes[:2]), p.nodes[2]), p.value) for p in parts)))
    for i, p in enumerate(parts):
        if p.kind == 'U':
            found.append((CHANGES[1], swap(i, nodes=(p.nodes[1], p.nodes[0], p.nodes[2]))))
        if p.kind == 'D':
            found.append((CHANGES[2], swap(i, nodes=p.nodes[::-1])))
        if p.kind == 'Q':
            found.append((CHANGES[3], swap(i, value='PNP' if p.value == 'NPN' else 'NPN')))
        for j in range(len(p.nodes)):
            if p.kind == 'U' and j == 2:
                continue  # an op-amp output stays where it is
            for n in nodes:
                if n != p.nodes[j]:
                    found.append((CHANGES[4], swap(i, nodes=[n if k == j else x for k, x in enumerate(p.nodes)])))
        if p.kind in 'RC' and 'C' in allowed:
            k = 'C' if p.kind == 'R' else 'R'
            found.append((CHANGES[5], swap(i, kind=k, value=START[k])))
        found.append((CHANGES[7], parts[:i] + parts[i + 1:]))
    rc = [i for i, p in enumerate(parts) if p.kind in 'RC']
    for i, j in combinations(rc, 2):
        if parts[i].kind != parts[j].kind:
            a, b = parts[i], parts[j]
            q = list(parts)
            q[i], q[j] = Part(a.ref, b.kind, a.nodes, b.value), Part(b.ref, a.kind, b.nodes, a.value)
            found.append((CHANGES[5], tuple(q)))
    for a, b in combinations(nodes, 2):
        for k in 'RC':
            if k in allowed:
                found.append((CHANGES[6], parts + (Part(f'{k}99', k, (a, b), START[k]),)))
    seen, out = {shape(parts)}, []
    for what, q in found:
        try:
            q = renamed(q)
            if any(p.kind not in allowed for p in q) or not q:
                continue
            check(q, task)
        except BadCircuit:
            continue
        s = shape(q)
        if s not in seen:
            seen.add(s)
            out.append((what, text(q)))
    return out


def repair(bench, task, starts, look=12, keep=3):
    """Tries every change of the given circuits: a glance at all, rough tuning of the best 12, full tuning of the best 3.
    Returns the results of the full tuning, best first, each with the change that made it."""
    found = {}
    for s in starts:
        for what, n in neighbours(s, task):
            found.setdefault(n, what)

    def best(op, nets, k):
        loss = {n: r['loss'] for n, r in zip(nets, bench.map(op, [{'netlist': n, 'task': task} for n in nets]))}
        return sorted(nets, key=loss.get)[:k]

    nets = best('screen', best('glance', list(found), look), keep)
    out = [{**r, 'change': found[n]} for n, r in zip(nets, bench.map('try', [{'netlist': n, 'task': task, 'tuned': True} for n in nets]))]
    return sorted(out, key=lambda r: (not r['good'], r['loss']))
