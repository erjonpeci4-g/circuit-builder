"""Writes handoff/demo.json from the corrected results.   python -m cb.demo <model name>"""
import json
import sys

from .client import HERE
from .grade import tasks


def load(path):
    return json.loads((HERE / 'results' / path).read_text(encoding='utf-8'))


if __name__ == '__main__':
    model = sys.argv[1]
    score, first = load(f'score-sealed-{model}.json'), load(f'first-score-sealed-{model}.json')
    rows = []
    for t in tasks(('sealed',)).values():
        run = load(f'regraded/sealed-{model}/{t["id"]}-0.json')['final']
        g, a = run['full loop']['grade'], run['model alone']
        copy = load(f'regraded/sealed-copy/{t["id"]}-copy.json')['final']['copy + tuning + repair']['grade']['passed']
        rows.append({'id': t['id'], 'title': t['title'], 'story': t['story'], 'group': t['group'], 'runs_met': score['full loop']['by_request'][t['id']],
                     'runs_met_first_scoring': first['full loop']['by_request'][t['id']], 'runs_met_ai_alone': score['model alone']['by_request'][t['id']], 'met_search_without_ai': copy,
                     'first_run': {'ai_wrote': a['netlist'], 'ai_failed_at': a['grade']['failed_at'], 'final_circuit': run['full loop']['netlist'], 'passed': g['passed'], 'failed_at': g['failed_at'], 'why': g['why'],
                                   'measured': [{'requirement': n['name'], 'ngspice': n['value'], 'xyce': x.get('value'), 'unit': n['unit'], 'ok': n['ok']}
                                                for n, x in zip(g.get('ngspice') or [], g.get('xyce') or [{}] * 99)],
                                   'copies_ok_of_100': g.get('copies_ok')}})
    methods = {k: {**{x: v[x] for x in ('share', 'lowest_run', 'highest_run', 'interval_95', 'groups')}, 'share_first_scoring': first[k]['share']} for k, v in score.items()}
    out = {'what': 'Real results of the sealed test, misses included. Simulated only, nothing was built.',
           'corrected': 'The scores are corrected. The first scoring was higher (full loop 52%) because the grader passed some circuits that do not do what was asked. '
                        'The checks were made stricter after the test and the same saved designs were graded again. The search and the feedback had used the old checks.',
           'date': '2026-12-29', 'model': 'Qwen3.5 4B, 4-bit', 'methods': methods, 'requests': rows}
    (HERE / 'handoff/demo.json').write_text(json.dumps(out, indent=1), encoding='utf-8', newline='\n')
