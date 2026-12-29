"""Grades every saved design again with the corrected grader. Designs nothing new and asks no model.

python -m cb.regrade      results/<set>-<model>/  ->  results/regraded/<set>-<model>/
"""
import json

from .client import HERE, Bench
from .custom import ready
from .grade import tasks

if __name__ == '__main__':
    T = {**tasks(), **{t['id']: t for t in ready()}}
    files = [f for d in sorted((HERE / 'results').iterdir()) if d.is_dir() and d.name.split('-')[0] in ('practice', 'sealed', 'ready', 'again') for f in sorted(d.glob('*.json'))]
    saved = {f: json.loads(f.read_text(encoding='utf-8')) for f in files}
    jobs = list(dict.fromkeys((r['task'], v['netlist']) for r in saved.values() for v in r['final'].values()))
    print(len(files), 'files,', len(jobs), 'different designs', flush=True)
    with Bench() as b:
        new = dict(zip(jobs, b.map('grade', [{'netlist': n, 'task': T[t]} for t, n in jobs])))
    changed = {}
    for f, r in saved.items():
        out = HERE / 'results' / 'regraded' / f.parent.name / f.name
        out.parent.mkdir(parents=True, exist_ok=True)
        final = {k: {'netlist': v['netlist'], 'passed_first_scoring': v['grade']['passed'], 'grade': new[r['task'], v['netlist']]} for k, v in r['final'].items()}
        out.write_text(json.dumps({'task': r['task'], 'run': r.get('run', 'copy'), 'final': final}), encoding='utf-8', newline='\n')
        for k, v in final.items():
            if v['passed_first_scoring'] != v['grade']['passed']:
                changed.setdefault((f.parent.name, r['task'], v['netlist'], v['grade']['passed'], v['grade']['failed_at'], v['grade']['why']), []).append(f'{k} #{r.get("run", 0)}')
    rows = [{'set': s, 'task': t, 'netlist': n, 'passes_now': p, 'failed_at': a, 'why': w, 'where': x} for (s, t, n, p, a, w), x in changed.items()]
    (HERE / 'results' / 'regraded' / 'changed.json').write_text(json.dumps(rows, indent=1), encoding='utf-8', newline='\n')
    for r in rows:
        print(r['set'], r['task'], 'PASSES NOW' if r['passes_now'] else 'fails now', r['failed_at'], '|', r['why'], '|', r['netlist'].replace('\n', '; '), '|', ', '.join(r['where']))
