"""Compares pairs of methods on the same requests, with a 95% range.   python -m cb.versus <practice|sealed> <model name>"""
import json
import random
import sys

from .client import HERE
from .grade import tasks
from .score import collect

PAIRS = [('full loop', 'model alone'), ('full loop', 'copy + tuning + repair'), ('full loop', '4 answers + tuning + repair'), ('full loop', 'same, no feedback'),
         ('one answer + tuning', 'model alone'), ('4 answers + tuning', 'one answer + tuning'), ('4 answers + tuning + repair', '4 answers + tuning'), ('4 answers + tuning', '4 answers + tuning, no examples')]

if __name__ == '__main__':
    which, model = sys.argv[1:3]
    ok, T, out = collect(which, model)[0], tasks((which,)), []
    share = lambda k, t: sum(ok[k][t]) / len(ok[k][t])
    for a, b in PAIRS:
        for group in ('all', *dict.fromkeys(t['group'] for t in T.values())):
            ids, rng = [t for t in ok[a] if group in ('all', T[t]['group'])], random.Random(1)
            d = {t: share(a, t) - share(b, t) for t in ids}
            m = sorted(sum(d[t] for t in rng.choices(ids, k=len(ids))) / len(ids) for _ in range(4000))
            out.append({'first': a, 'second': b, 'group': group, 'difference': round(sum(d.values()) / len(ids), 4), 'interval_95': [round(m[100], 4), round(m[3899], 4)]})
            print(f'{a} against {b}, {group}: {out[-1]["difference"]:+.0%} ({m[100]:+.0%} to {m[3899]:+.0%})')
    (HERE / f'results/versus-{which}.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
