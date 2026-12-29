"""Builds app/library: every design the app can open without any simulator, from stored results.

python -m cb.library <model name>     needs results/sealed-<model>, results/sealed-copy, results/ready-<model>
and their corrected grades (python -m cb.regrade)
"""
import json
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor

from .client import HERE, Bench
from .custom import ready
from .grade import tasks
from .pipeline import boards, pack, record

EXAMPLES = ['s10', 's13', 's17', 's08']  # hum remover, switch with memory, sharp filter, mixer


def main():
    model = sys.argv[1]
    lib, work = HERE / 'app' / 'library', HERE / 'data' / 'boards'
    tests, extra = tasks(('sealed',)), {t['id']: t for t in ready()}
    result = {}
    for folder, T in ((f'sealed-{model}', tests), (f'ready-{model}', extra)):
        for t in T:
            result[t] = json.loads((HERE / f'results/{folder}/{t}-0.json').read_text(encoding='utf-8'))
            result[t]['final'] = json.loads((HERE / f'results/regraded/{folder}/{t}-0.json').read_text(encoding='utf-8'))['final']
    for f in (HERE / f'results/again-{model}').glob('*-0.json'):  # the sharp filters, designed once more with the corrected checks
        r = json.loads(f.read_text(encoding='utf-8'))
        r['final'] = json.loads((HERE / f'results/regraded/again-{model}/{f.name}').read_text(encoding='utf-8'))['final']
        result[r['task']] = r
    with Bench() as b, ThreadPoolExecutor(3) as pool:
        both = {**tests, **extra}
        recs = dict(zip(both, pool.map(lambda t: record(b, both[t], result[t]['rounds'][0]['answers'][0], result[t]['final']['full loop'], len(result[t]['rounds'])), both)))
    good = [r for r in recs.values() if r['grade']['passed']]
    jobs = [{'name': r['id'], 'title': r['title'], 'netlist': r['grade']['netlist'], 'ports': r['ports']} for r in good]
    with ThreadPoolExecutor(2) as pool:
        made = {k: v for part in pool.map(lambda i: boards(jobs[i::2], work / str(i)), range(2)) for k, v in part.items()}
    if lib.exists():
        shutil.rmtree(lib)
    lib.mkdir()
    for i, j in enumerate(jobs):
        recs[j['name']]['board'] = made[j['name']]
        if made[j['name']].get('ok'):
            pack(work / str(i % 2) / j['name'], j['name'], lib)
    for r in recs.values():
        r['file'] = r['id']
        (lib / f'{r["id"]}.json').write_text(json.dumps(r, separators=(',', ':')), encoding='utf-8')
    score = json.loads((HERE / f'results/score-sealed-{model}.json').read_text(encoding='utf-8'))
    copy = {t: json.loads((HERE / f'results/regraded/sealed-copy/{t}-copy.json').read_text(encoding='utf-8'))['final']['copy + tuning + repair']['grade']['passed'] for t in tests}
    first = json.loads((HERE / f'results/first-score-sealed-{model}.json').read_text(encoding='utf-8'))
    index = {'tests': [{'id': t, 'title': tests[t]['title'], 'first': result[t]['final']['model alone']['grade']['passed'], 'search': copy[t], 'passed': recs[t]['grade']['passed']} for t in tests],
             'ready': [{'id': t, 'kind': extra[t]['kind'], 'value': float(t.split('-')[1])} for t in extra if recs[t].get('board', {}).get('ok')],
             'score': {'runs': score['full loop']['runs'], 'alone': score['model alone']['share'], 'search': score['copy + tuning + repair']['share'], 'full': score['full loop']['share'],
                       'new_search': score['copy + tuning + repair']['groups']['new kind'], 'new_full': score['full loop']['groups']['new kind'], 'first_full': first['full loop']['share'], 'first_search': first['copy + tuning + repair']['share']}}
    show = [t for t in [*EXAMPLES, *tests] if recs[t].get('board', {}).get('ok')]
    index['examples'] = [{'id': t, 'title': tests[t]['title']} for t in dict.fromkeys(show)][:4]
    (lib / 'index.json').write_text(json.dumps(index), encoding='utf-8')
    print(f'{len(recs)} designs, {len(good)} passed, {sum(m.get("ok", False) for m in made.values())} boards')
    print('not solved:', [r['id'] for r in recs.values() if not r['grade']['passed']], 'no board:', [k for k, m in made.items() if not m.get('ok')])


if __name__ == '__main__':
    main()
