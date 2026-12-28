"""Every request must have a reference solution that passes its own grader.   python -m cb.check_references"""
import json

from .grade import many, tasks

if __name__ == '__main__':
    T = tasks()
    out = many([(t['reference'], t) for t in T.values()])
    for t, r in zip(T.values(), out):
        worst = max([max(v for k, v in a.items() if k not in ('ok', 'why')) for a in r.get('agreement', []) if len(a) > 1 and 'why' not in a], default=0)
        print('ok ' if r['passed'] else 'BAD', t['id'], t['kind'], r.get('copies_ok'), f'{worst:.5f}', r['failed_at'] or '', r['why'])
        if not r['passed']:
            print('    ', [(c['name'][:40], c['value']) for c in r.get('ngspice', [])], r.get('agreement'))
    print(sum(r['passed'] for r in out), 'of', len(out))
    json.dump(out, open('results/references.json', 'w'), indent=1)
