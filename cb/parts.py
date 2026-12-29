"""The parts a design may use, their real purchasable values, and the parser that turns text into a checked circuit.

Text written by a model is never passed to a simulator. It is read here line by line, anything that is not a plain
resistor, capacitor, diode, transistor or op-amp is refused, and the simulator files are written by deck.py.
"""
import math
import re
from dataclasses import dataclass, replace

E12 = [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2]
E24 = [1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0, 3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1]


def _series(base, lo, hi):
    out = [round(m * 10.0 ** d, 15) for d in range(-13, 8) for m in base]
    return sorted(v for v in out if lo * 0.999 <= v <= hi * 1.001)


VALUES = {'R': _series(E24, 10, 10e6), 'C': _series(E12, 10e-12, 100e-6)}
SUFFIX = {'t': 1e12, 'g': 1e9, 'meg': 1e6, 'k': 1e3, '': 1.0, 'm': 1e-3, 'u': 1e-6, 'n': 1e-9, 'p': 1e-12}
KINDS = {'R': 2, 'C': 2, 'D': 2, 'Q': 3, 'U': 3}
MODELS = {'D': ['1N4148', 'LED'], 'Q': ['NPN', 'PNP'], 'U': ['OPAMP']}
PORTS = {'in', 'in2', 'out', 'vcc', 'vee', '0'}


class BadCircuit(ValueError):
    """The text is not a circuit we can accept. The message says why, in words a model or person can act on."""


@dataclass(frozen=True)
class Part:
    ref: str
    kind: str
    nodes: tuple
    value: object  # a number for R and C, a model name for the rest


def parse_value(text, kind):
    m = re.fullmatch(r'([0-9]*\.?[0-9]+(?:e[+-]?\d+)?)\s*(meg|[tgkmunp\u00b5\u03bc]?)(ohms?|f|farad|\u03c9|\u2126|r)?', text.strip().lower())
    if not m:
        raise BadCircuit(f'cannot read the value "{text[:20]}"')
    suffix = m[2].replace('\u00b5', 'u').replace('\u03bc', 'u')
    if kind == 'R' and suffix == 'm':
        suffix = 'meg'  # nobody means a milliohm here; SPICE itself would read 1M as 0.001
    return float(m[1]) * SUFFIX[suffix]


def snap(value, kind):
    return min(VALUES[kind], key=lambda v: abs(math.log(v / value)))


def is_buyable(value, kind):
    return abs(snap(value, kind) / value - 1) < 1e-6


def show(value):
    """4700 -> 4.7k, 1e-08 -> 10n"""
    for s, f in (('meg', 1e6), ('k', 1e3), ('', 1), ('m', 1e-3), ('u', 1e-6), ('n', 1e-9), ('p', 1e-12)):
        if value >= f * 0.9999999:
            return f'{value / f:.6g}{s}'
    return f'{value:.6g}'


def parse(text):
    """Netlist text -> tuple of Parts. Raises BadCircuit."""
    parts, seen = [], set()
    if len(text) > 6000:
        raise BadCircuit('too long')
    for raw in text.splitlines():
        line = re.split(r'[;#]|//', raw)[0].strip().strip('`')
        if not line or line[0] == '*' or line.lower() in ('.end', 'spice', 'netlist'):
            continue
        w = line.replace(',', ' ').split()
        ref, kind = w[0].upper(), w[0][0].upper()
        if kind == 'X':
            kind, ref = 'U', 'U' + ref[1:]
        if kind not in KINDS or not re.fullmatch(r'[A-Z]\w{0,7}', ref):
            raise BadCircuit(f'"{line[:40]}" is not allowed: only R, C, D, Q and U parts may be used')
        n = KINDS[kind]
        if len(w) != n + 2:
            raise BadCircuit(f'"{line[:60]}" needs {n} connections and one value')
        nodes = []
        for x in w[1:1 + n]:
            x = x.lower()
            x = '0' if x in ('gnd', 'ground', 'vss', '0') else x
            if not re.fullmatch(r'\w{1,12}', x):
                raise BadCircuit(f'bad connection name "{x[:20]}"')
            nodes.append(x)
        if ref in seen:
            raise BadCircuit(f'{ref} is used twice')
        seen.add(ref)
        if kind in 'RC':
            value = parse_value(w[-1], kind)
            lo, hi = VALUES[kind][0], VALUES[kind][-1]
            if not lo * 0.95 <= value <= hi * 1.05:
                raise BadCircuit(f'{ref} is {show(value) if value > 0 else value}, outside the range {show(lo)} to {show(hi)}')
        else:
            value = w[-1].upper()
            if value not in MODELS[kind]:
                raise BadCircuit(f'{ref} must be one of {", ".join(MODELS[kind])}')
        parts.append(Part(ref, kind, tuple(nodes), value))
    if not parts:
        raise BadCircuit('there are no parts')
    return tuple(parts)


def text(parts):
    return '\n'.join(' '.join([p.ref, *p.nodes, show(p.value) if p.kind in 'RC' else p.value]) for p in parts)


def rounded(parts):
    return tuple(replace(p, value=snap(p.value, p.kind)) if p.kind in 'RC' else p for p in parts)


def check(parts, task, buyable=True):
    """Structural rules that need no simulator. Returns nothing, raises BadCircuit."""
    have = {'0', 'out', *task['ports']}
    limit = task.get('max_parts', 16)
    if len(parts) > limit:
        raise BadCircuit(f'{len(parts)} parts, but at most {limit} are allowed')
    touch, dc = {}, {}
    for node in have:
        touch[node] = 0
    outside = {n for g in task.get('given', []) for n in g['nodes']} | {'0', *task['ports']}
    for p in parts:
        if len(set(p.nodes)) == 1:
            raise BadCircuit(f'{p.ref} has all its ends on the same point, so it does nothing')
        if p.kind == 'U' and 'vcc' not in have:
            raise BadCircuit(f'{p.ref} is an op-amp, but this request has no supply to power it')
        for n in p.nodes:
            if n in PORTS and n not in have:
                raise BadCircuit(f'{p.ref} uses "{n}", which this request does not have')
            touch[n] = touch.get(n, 0) + 1
        if buyable and p.kind in 'RC' and not is_buyable(p.value, p.kind):
            raise BadCircuit(f'{p.ref} = {show(p.value)} is not a value you can buy')
        # connections that carry a steady current, used below to find points left floating
        if p.kind in 'RD':
            links = [p.nodes]
        elif p.kind == 'Q':
            links = [p.nodes[:2], p.nodes[1:]]
        elif p.kind == 'U':
            links = [(p.nodes[2], '0')]
        else:
            links = []
        for a, b in links:
            dc.setdefault(a, set()).add(b)
            dc.setdefault(b, set()).add(a)
    if not touch['out']:
        raise BadCircuit('nothing is connected to "out"')
    for port in task.get('must_use', []):
        if not touch.get(port):
            raise BadCircuit(f'nothing is connected to "{port}"')
    for n, k in touch.items():
        if n not in PORTS and k < 2:
            raise BadCircuit(f'"{n}" is connected to only one part, so it leads nowhere')
    # harness: sources and loads give a steady path too
    for g in task.get('given', []):
        if g['kind'] in 'RDI':
            a, b = g['nodes']
            if g['kind'] != 'I':
                dc.setdefault(a, set()).add(b)
                dc.setdefault(b, set()).add(a)
    reached, todo = set(), ['0', *[p for p in task['ports'] if p not in task.get('current_ports', [])]]
    while todo:
        n = todo.pop()
        if n not in reached:
            reached.add(n)
            todo += dc.get(n, ())
    loose = [n for n in touch if touch[n] and n not in reached]
    if loose:
        raise BadCircuit(f'"{loose[0]}" has no steady path to ground, so its voltage is undefined')
