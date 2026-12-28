"""Finds part values for a fixed circuit: a small evolution strategy (CMA-ES) on the logarithms of the values, then a
walk over values you can actually buy, judged on copies with ordinary part tolerances. Uses ngspice only: Xyce stays
unseen until the final grading, so it is a real second opinion.
"""
import math

import numpy as np

from . import sim
from .grade import rest_point, spread
from .measure import met, miss, value
from .parts import VALUES, BadCircuit, Part, check, parse, rounded, snap, text

SEED, COPIES = 7, 40  # the grader uses other random copies


def cost(m):
    return 0.1 * m * m if m <= 1 else 0.1 + math.log1p(3 * (m - 1))


def losses(parts, task, samples):
    """One loss per set of values, and whether each set meets every requirement."""
    runs = [sim.ngspice(parts, task, b, samples) for b in task['benches']]
    out, ok = np.zeros(len(samples)), np.ones(len(samples), bool)
    for i in range(len(samples)):
        for c in task['checks']:
            v = value(c, runs[c['bench']][i])
            out[i] += cost(miss(c, v))
            ok[i] &= met(c, v)
    return out, ok


def report(parts, task):
    """What the finished design does, in numbers and in words for the next attempt."""
    runs = [sim.ngspice(parts, task, b)[0] for b in task['benches']]
    values = [value(c, runs[c['bench']]) for c in task['checks']]
    lines = [f'- {c["name"]}: ' + ('nothing measurable' if v != v else f'got {v:.3g} {c["unit"]}') + (' (ok)' if met(c, v) else ' (NOT met)') for c, v in zip(task['checks'], values)]
    good, note = all(met(c, v) for c, v in zip(task['checks'], values)), ''
    if good and any(p.kind == 'U' for p in parts) and not task.get('bistable'):
        good, note = rest_point(parts, task, runs)
    share = 0.0
    if good:
        _, ok = losses(parts, task, spread(parts, np.random.default_rng(SEED), COPIES))
        share = float(ok.mean())
        if share < 0.97:
            note = f'only {share:.0%} of copies built from ordinary parts work'
    loss = sum(cost(miss(c, v)) for c, v in zip(task['checks'], values)) + (0 if good else 1) + (1 - share)
    return {'netlist': text(parts), 'loss': loss, 'good': good and share >= 0.97, 'copies': share, 'lines': lines, 'note': note}


def tune(parts, task, seed=0, budget=480, rough=False):
    rng = np.random.default_rng(seed)
    slow = any(b['kind'] == 'tran' for b in task['benches'])
    if rough:
        budget = 64 if slow else 128
    elif slow:
        budget //= 2
    free = [p for p in parts if p.kind in 'RC']
    n = len(free)
    if not n:
        return float(losses(parts, task, [{}])[0][0]) if rough else parts
    lo = np.log([VALUES[p.kind][0] for p in free])
    hi = np.log([VALUES[p.kind][-1] for p in free])
    start = np.clip(np.log([p.value for p in free]), lo, hi)

    def score(xs):
        return losses(parts, task, [{(p.ref, 'v'): math.exp(v) for p, v in zip(free, np.clip(x, lo, hi))} for x in xs])[0]

    # CMA-ES, textbook form (Hansen's tutorial), started at the values the model wrote
    lam = 16
    mu = lam // 2
    w = np.log(mu + 0.5) - np.log(np.arange(1, mu + 1))
    w /= w.sum()
    mueff = 1 / (w ** 2).sum()
    cc, cs = (4 + mueff / n) / (n + 4 + 2 * mueff / n), (mueff + 2) / (n + mueff + 5)
    c1 = 2 / ((n + 1.3) ** 2 + mueff)
    cmu = min(1 - c1, 2 * (mueff - 2 + 1 / mueff) / ((n + 2) ** 2 + mueff))
    damp = 1 + 2 * max(0, math.sqrt((mueff - 1) / (n + 1)) - 1) + cs
    chi = math.sqrt(n) * (1 - 1 / (4 * n) + 1 / (21 * n * n))
    mean, sigma, cov, pc, ps = start.copy(), 0.7, np.eye(n), np.zeros(n), np.zeros(n)
    best, best_loss = start.copy(), float(score([start])[0])
    for g in range(budget // lam):
        if best_loss < 0.02 * len(task['checks']):
            break
        d, b = np.linalg.eigh(cov)
        d = np.sqrt(np.maximum(d, 1e-14))
        y = (rng.standard_normal((lam, n)) * d) @ b.T
        xs = mean + sigma * y
        ls = score(xs)
        # designs outside the buyable range are pulled back, with a price for how far out they were
        ls = ls + ((xs - np.clip(xs, lo, hi)) ** 2).sum(1)
        order = np.argsort(ls, kind='stable')
        if ls[order[0]] < best_loss:
            best, best_loss = np.clip(xs[order[0]], lo, hi), float(ls[order[0]])
        step = w @ y[order[:mu]]
        mean = mean + sigma * step
        ps = (1 - cs) * ps + math.sqrt(cs * (2 - cs) * mueff) * (b @ ((b.T @ step) / d))
        hs = np.linalg.norm(ps) / math.sqrt(1 - (1 - cs) ** (2 * (g + 1))) < (1.4 + 2 / (n + 1)) * chi
        pc = (1 - cc) * pc + hs * math.sqrt(cc * (2 - cc) * mueff) * step
        cov = (1 - c1 - cmu) * cov + c1 * np.outer(pc, pc) + cmu * (y[order[:mu]].T * w) @ y[order[:mu]]
        sigma = min(sigma * math.exp((cs / damp) * (np.linalg.norm(ps) / chi - 1)), 2.0)

    if rough:
        return best_loss

    # walk over buyable values
    at = [VALUES[p.kind].index(snap(math.exp(v), p.kind)) for p, v in zip(free, best)]
    copies = 4 if slow else 10
    noise = spread([Part(p.ref, p.kind, p.nodes, 1.0) for p in free] + [p for p in parts if p.kind not in 'RC'], np.random.default_rng(SEED + 1), copies)

    def robust(idx):
        samples = []
        for ix in idx:
            v = {(p.ref, 'v'): VALUES[p.kind][i] for p, i in zip(free, ix)}
            samples += [{**extra_nominal(parts), **v}] + [{k: (v[k] * f if k in v else f) for k, f in s.items()} for s in noise]
        return losses(parts, task, samples)[0].reshape(len(idx), -1).mean(1)

    now = float(robust([at])[0])
    for _ in range(6 if slow else 12):
        moves = [at[:i] + [at[i] + s] + at[i + 1:] for i in range(n) for s in (-2, -1, 1, 2) if 0 <= at[i] + s < len(VALUES[free[i].kind])]
        if not slow and n <= 8:  # two parts at once, so a ratio can stay while its size moves
            moves += [[min(max(a + (s if k == i else r if k == j else 0), 0), len(VALUES[p.kind]) - 1) for k, (a, p) in enumerate(zip(at, free))]
                      for i in range(n) for j in range(i) for s in (-1, 1) for r in (-1, 1)]
        moves += [[min(max(a + s * int(t), 0), len(VALUES[p.kind]) - 1) for a, t, p in zip(at, rng.integers(-1, 2, n), free)] for s in (1, -1) for _ in range(4)]
        ls = robust(moves)
        k = int(np.argmin(ls))
        if ls[k] >= now - 1e-4:
            break
        at, now = moves[k], float(ls[k])
    new = {p.ref: VALUES[p.kind][i] for p, i in zip(free, at)}
    return tuple(Part(p.ref, p.kind, p.nodes, new.get(p.ref, p.value)) for p in parts)


def extra_nominal(parts):
    """Transistors and op-amps back at their nominal values, because ngspice keeps the last change."""
    from . import deck
    out = {}
    for p in parts:
        if p.kind == 'U':
            out[p.ref, 'cc'], out[p.ref, 'vos'] = deck.CC, deck.VOS
        elif p.kind == 'Q':
            out[p.ref, 'bf'] = deck.BF
        elif p.kind == 'D':
            out[p.ref, 'is'] = deck.DIODE_IS[p.value]
    return out


def read(netlist, task):
    """Text from a model -> parts with buyable values, or BadCircuit."""
    parts = rounded(parse(netlist))
    only = task.get('only')
    if only and any(p.kind not in only for p in parts):
        raise BadCircuit(f'only these part types are allowed here: {", ".join(only)}')
    check(parts, task)
    return parts


def try_design(netlist, task, tuned=True, seed=0):
    try:
        parts = read(netlist, task)
    except BadCircuit as e:
        return {'netlist': netlist, 'loss': 99.0, 'good': False, 'copies': 0.0, 'lines': [], 'note': str(e)}
    return report(tune(parts, task, seed) if tuned else parts, task)


def glance(netlist, task):
    """A very quick look at a circuit: the best loss among a few widely scattered sets of values."""
    try:
        parts = read(netlist, task)
    except BadCircuit:
        return {'loss': 99.0}
    rng = np.random.default_rng(SEED)
    slow = any(b['kind'] == 'tran' for b in task['benches'])
    sets = [{(p.ref, 'v'): float(np.clip(p.value * math.exp(k and rng.normal(0, 1.5)), VALUES[p.kind][0], VALUES[p.kind][-1])) for p in parts if p.kind in 'RC'} for k in range(6 if slow else 16)]
    return {'loss': float(losses(parts, task, sets)[0].min())}


def screen(netlist, task):
    """A quick look at a circuit: the loss it reaches with a few steps of tuning."""
    try:
        return {'loss': tune(read(netlist, task), task, rough=True)}
    except BadCircuit:
        return {'loss': 99.0}
