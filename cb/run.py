"""Runs the design loop and every comparison on a set of requests.

python -m cb.run <practice|sealed> <model name> [runs]     (needs the model server, see serve.py)
python -m cb.run <practice|sealed> copy                    (the baseline without AI)

Every answer of the model and every result is stored in results/<set>-<model>/, one file per request and run, so an
interrupted run continues where it stopped.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .client import HERE, Bench, chat
from .grade import tasks
from .propose import messages, nearest, netlist

ANSWERS, ROUNDS, TEMPERATURE, EXAMPLES = 4, 3, 0.7, 2  # chosen on the practice requests


class Designer:
    def __init__(self, bench, log=print):
        self.b, self.cache, self.log = bench, {}, log

    def tried(self, task, nets, tuned):
        """Results for several circuits, in order, asking the simulators only once for equal ones."""
        todo = [n for n in dict.fromkeys(nets) if (task['id'], n, tuned) not in self.cache]
        for n, r in zip(todo, self.b.map('try', [{'netlist': n, 'task': task, 'tuned': tuned} for n in todo])):
            self.cache[task['id'], n, tuned] = r
        return [self.cache[task['id'], n, tuned] for n in nets]

    def ask(self, task, run, rnd, n=ANSWERS, examples=EXAMPLES, tried=()):
        msgs = messages(task, examples, tried)
        with ThreadPoolExecutor(n) as pool:
            return list(pool.map(lambda i: chat(msgs, 1000 * run + 100 * rnd + i, TEMPERATURE), range(n)))

    def loop(self, task, run=0, first=None, step=lambda *a: None):
        """The full loop. Returns the final design and what happened in each round."""
        seen, rounds, best = [], [], None
        for rnd in range(ROUNDS):
            answers = first if rnd == 0 and first else self.ask(task, run, rnd, tried=seen)
            nets = [netlist(a) for a in answers]
            step('answers', rnd, nets)
            res = self.tried(task, nets, True)
            rounds.append({'answers': answers, 'tuned': res})
            for r in res:
                if best is None or r['loss'] < best['loss']:
                    best = r
            step('tuned', rnd, best)
            if best['good']:
                break
            pool, kinds = sorted((r for x in rounds for r in x['tuned']), key=lambda r: r['loss']), []
            seen = []
            for r in pool:  # show the two best circuits that differ, not one twice
                if r['netlist'] not in kinds and len(seen) < 2:
                    kinds.append(r['netlist'])
                    seen.append(r)
        return best, rounds


def pick(res):
    good = [r for r in res if r['good']] or res
    return min(good, key=lambda r: r['loss'])


def one(d, task, run):
    t0 = time.time()
    first = d.ask(task, run, 0)
    t1 = time.time()
    nets = [netlist(a) for a in first]
    raw, tuned = d.tried(task, nets, False), d.tried(task, nets, True)
    final = {'model alone': raw[0], 'best of 4, no tuning': pick(raw), 'one answer + tuning': tuned[0], '4 answers + tuning': pick(tuned)}
    final['full loop'], rounds = d.loop(task, run, first)
    if len(rounds) > 1:  # the same number of extra answers, but without telling the model what went wrong
        extra = [netlist(a) for r in range(1, ROUNDS) for a in d.ask(task, run, 10 + r)]
        final['more answers, no feedback'] = pick([*tuned, *d.tried(task, extra, True)])
    else:
        final['more answers, no feedback'] = final['full loop']
    plain = [netlist(a) for a in d.ask(task, run, 20, examples=0)]
    final['model alone, no examples'] = d.tried(task, plain[:1], False)[0]
    final['4 answers + tuning, no examples'] = pick(d.tried(task, plain, True))
    same = list(dict.fromkeys(r['netlist'] for r in final.values()))
    graded = dict(zip(same, d.b.map('grade', [{'netlist': n, 'task': task} for n in same])))
    return {'task': task['id'], 'run': run, 'seconds_first_answers': t1 - t0, 'seconds': time.time() - t0, 'rounds': rounds,
            'final': {k: {'netlist': r['netlist'], 'thought_good': r['good'], 'grade': graded[r['netlist']]} for k, r in final.items()}}


def baseline(d, task):
    """No AI: take the practice circuit whose request is worded most like this one."""
    ref = nearest(task, 1)[0]
    out = {'copy the closest example': d.tried(task, [ref['reference']], False)[0], 'copy + tuning': d.tried(task, [ref['reference']], True)[0]}
    return {'task': task['id'], 'copied': ref['id'], 'final': {k: {'netlist': r['netlist'], 'thought_good': r['good'], 'grade': d.b.get(d.b.send('grade', netlist=r['netlist'], task=task))} for k, r in out.items()}}


def main():
    which, model, runs = sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1
    out = HERE / 'results' / f'{which}-{model}'
    out.mkdir(parents=True, exist_ok=True)
    T = list(tasks((which,)).values())
    with Bench() as b:
        d = Designer(b)

        def job(x):
            task, run = x
            path = out / f'{task["id"]}-{run}.json'
            if not path.exists():
                r = baseline(d, task) if run == 'copy' else one(d, task, run)
                tmp = path.with_suffix('.part')
                tmp.write_text(json.dumps(r), encoding='utf-8')
                tmp.replace(path)
                print(path.stem, {k: v['grade']['passed'] for k, v in r['final'].items()}, flush=True)

        with ThreadPoolExecutor(3) as pool:
            list(pool.map(job, [(t, 'copy') for t in T] if model == 'copy' else [(t, r) for r in range(runs) for t in T]))


if __name__ == '__main__':
    main()
