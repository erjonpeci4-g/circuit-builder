"""Adds up the stored results of cb.run.   python -m cb.score <practice|sealed> <model name> [first]

Uses the corrected grades in results/regraded (see cb/regrade.py). With "first": the grades of the first scoring.

Every number is a share of (request, run) pairs whose final circuit passed all five steps of the grader. The range is the
lowest and highest single run. The interval resamples the requests, not the runs, because runs of one request are alike.
"""
import json
import random
import sys

from .client import HERE
from .grade import tasks

ORDER = ['copy the closest example', 'copy + tuning', 'copy + tuning + repair', 'model alone, no examples', 'model alone', 'best of 4, no tuning', '4 answers + tuning, no examples',
         'one answer + tuning', '4 answers + tuning', '4 answers + tuning + repair', 'same, no feedback', 'full loop']


def collect(which, model, first=False):
    """{variant: {task: [passed, ...]}} and {variant: {task: [step it failed at, ...]}}"""
    ok, why = {}, {}
    for folder in (f'{which}-copy', f'{which}-{model}'):
        for f in sorted((HERE / 'results' / ('' if first else 'regraded') / folder).glob('*.json')):
            r = json.loads(f.read_text(encoding='utf-8'))
            for k, v in r['final'].items():
                g = v['grade']
                ok.setdefault(k, {}).setdefault(r['task'], []).append(bool(g['passed']))
                why.setdefault(k, {}).setdefault(r['task'], []).append(g.get('failed_at'))
    return ok, why


def interval(by_task, n=4000):
    rng, ids = random.Random(1), list(by_task)
    means = sorted(sum(sum(by_task[t]) / len(by_task[t]) for t in rng.choices(ids, k=len(ids))) / len(ids) for _ in range(n))
    return means[int(n * .025)], means[int(n * .975)]


def table(which, model, first=False):
    ok, why = collect(which, model, first)
    T, out = tasks((which,)), {}
    for k in [k for k in ORDER if k in ok]:
        v = ok[k]
        runs = [sum(r) / len(r) for r in zip(*v.values())]
        share = lambda ids: round(sum(sum(v[t]) / len(v[t]) for t in ids) / len(ids), 4) if ids else None
        out[k] = {'share': share(list(v)), 'lowest_run': min(runs), 'highest_run': max(runs), 'interval_95': interval(v), 'requests': len(v), 'runs': len(runs),
                  'groups': {g: share([t for t in v if T[t]['group'] == g]) for g in dict.fromkeys(T[t]['group'] for t in v)},
                  'by_request': {t: f'{sum(v[t])}/{len(v[t])}' for t in v}, 'failed_at': {t: why[k][t] for t in v if not all(v[t])}}
    return out


if __name__ == '__main__':
    (which, model), first = sys.argv[1:3], sys.argv[3:] == ['first']
    r = table(which, model, first)
    (HERE / 'results' / f'{"first-" if first else ""}score-{which}-{model}.json').write_text(json.dumps(r, indent=1), encoding='utf-8')
    for k, v in r.items():
        print(f'{k:34} {v["share"]:6.1%}  runs {v["lowest_run"]:.0%} to {v["highest_run"]:.0%}  95% {v["interval_95"][0]:.0%} to {v["interval_95"][1]:.0%}  ' + '  '.join(f'{g} {s:.0%}' for g, s in v['groups'].items()))
    full = r.get('full loop', {})
    print('full loop misses:', {t: (full['by_request'][t], full['failed_at'][t]) for t in full.get('failed_at', {})})
