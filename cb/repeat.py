"""Does a second run give the same result?   python -m cb.repeat <practice|sealed> <model name>

Takes the stored answers of the model for run 0 and does everything after them again from nothing: values, wiring changes, both
simulators. Compares every verdict with the stored one. Needs no graphics card.
"""
import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .client import HERE, Bench
from .grade import tasks
from .run import Designer, Kept, Notebook, one

if __name__ == '__main__':
    which, model = sys.argv[1:3]
    with tempfile.TemporaryDirectory() as empty, Bench() as b:
        d = Designer(b, Notebook(HERE / 'answers' / f'{which}-{model}'))
        d.kept = Kept(Path(empty))
        todo = list(tasks((which,)).values())
        with ThreadPoolExecutor(3) as pool:
            again = list(pool.map(lambda t: one(d, t, 0), todo))
    verdicts = netlists = total = 0
    changed = []
    for r in again:
        old = json.loads((HERE / f'results/{which}-{model}/{r["task"]}-0.json').read_text(encoding='utf-8'))
        for k, v in r['final'].items():
            total += 1
            netlists += v['netlist'] == old['final'][k]['netlist']
            if v['grade']['passed'] == old['final'][k]['grade']['passed']:
                verdicts += 1
            else:
                changed.append(f'{r["task"]}: {k}')
    out = {'set': which, 'requests': len(again), 'compared': total, 'same_verdict': verdicts, 'same_circuit': netlists, 'changed': changed}
    (HERE / f'results/repeat-{which}.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    print(out)
