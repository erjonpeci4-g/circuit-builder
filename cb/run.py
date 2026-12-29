"""Runs the design loop and every comparison on a set of requests.

python -m cb.run ask <practice|sealed> <model name>            writes the model answers that are needed (needs serve.py)
python -m cb.run work <practice|sealed> <model name> [runs]    simulates, tunes, repairs, grades (no graphics card)
python -m cb.run work <practice|sealed> copy                   the baseline without AI

"work" stops a request when it needs a new answer from the model and lists it in answers/<set>-<model>/wanted.json; "ask"
writes those answers. The set "ready" holds the requests the app opens with: only the full loop runs on them.
"again" is its sharp low-pass filters, designed once more after the checks were corrected. The two take turns until nothing is wanted, so the graphics card is only held while the model
writes. Every answer and every result is stored, so an interrupted run continues where it stopped.
"""
import hashlib
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .client import HERE, Bench, chat
from .custom import ready
from .grade import tasks
from .propose import messages, nearest, netlist
from .repair import repair

ANSWERS, ROUNDS, TEMPERATURE, EXAMPLES, CHANGES = 4, 3, 0.7, 2, 2  # chosen on the practice requests


class Waiting(Exception):
    """The model has to write something first."""


class Notebook:
    """Answers of the model kept on disk, under the exact words that were asked."""

    def __init__(self, folder):
        self.folder, self.wanted, self.lock = folder, {}, threading.Lock()
        folder.mkdir(parents=True, exist_ok=True)

    def ask(self, msgs, seeds):
        got, missing = [], False
        for s in seeds:
            key = hashlib.sha256(json.dumps([msgs, s, TEMPERATURE]).encode()).hexdigest()[:20]
            f = self.folder / f'{key}.json'
            if f.exists():
                got.append(json.loads(f.read_text(encoding='utf-8'))['answer'])
            else:
                with self.lock:
                    self.wanted[key] = {'messages': msgs, 'seed': s}
                missing = True
        if missing:
            raise Waiting
        return got

    def fill(self):
        f = self.folder / 'wanted.json'
        todo = [(k, w) for k, w in (json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}).items() if not (self.folder / f'{k}.json').exists()]
        t0 = time.time()

        def one(x):
            key, w = x
            out = self.folder / f'{key}.json'
            tmp = out.with_suffix('.part')
            tmp.write_text(json.dumps({'seed': w['seed'], 'answer': chat(w['messages'], w['seed'], TEMPERATURE)}), encoding='utf-8')
            tmp.replace(out)
        with ThreadPoolExecutor(5) as pool:
            list(pool.map(one, todo))
        print(f'{len(todo)} answers in {time.time() - t0:.0f} s', flush=True)


class Kept:
    """Results of tuning and repair on disk, so continuing a stopped run does not repeat them. A change in the code or the
    request gives them a new name."""
    CODE = ('tune', 'repair', 'parts', 'deck', 'sim', 'measure', 'grade')

    def __init__(self, folder):
        self.folder = folder
        self.code = hashlib.sha256(b''.join((HERE / f'cb/{f}.py').read_bytes() for f in self.CODE)).hexdigest()
        folder.mkdir(parents=True, exist_ok=True)

    def path(self, task, *what):
        return self.folder / f'{hashlib.sha256(json.dumps([self.code, task, what]).encode()).hexdigest()[:24]}.json'

    def get(self, *key):
        f = self.path(*key)
        return json.loads(f.read_text(encoding='utf-8')) if f.exists() else None

    def put(self, result, *key):
        f = self.path(*key)
        tmp = f.with_suffix(f'.{threading.get_ident()}')
        tmp.write_text(json.dumps(result), encoding='utf-8')
        tmp.replace(f)


class Designer:
    def __init__(self, bench, notebook=None):
        self.b, self.notebook, self.kept = bench, notebook, Kept(HERE / 'data' / 'kept')

    def tried(self, task, nets, tuned):
        """Results for several circuits, in order, asking the simulators only once for equal ones."""
        have = {n: self.kept.get(task, n, tuned) for n in dict.fromkeys(nets)}
        todo = [n for n, r in have.items() if r is None]
        for n, r in zip(todo, self.b.map('try', [{'netlist': n, 'task': task, 'tuned': tuned} for n in todo])):
            have[n] = r
            self.kept.put(r, task, n, tuned)
        return [have[n] for n in nets]

    def ask(self, task, run, rnd, n=ANSWERS, examples=EXAMPLES, tried=()):
        msgs, seeds = messages(task, examples, tried), [1000 * run + 100 * rnd + i for i in range(n)]
        if self.notebook:
            return self.notebook.ask(msgs, seeds)
        with ThreadPoolExecutor(n) as pool:
            return list(pool.map(lambda s: chat(msgs, s, TEMPERATURE), seeds))

    def repaired(self, task, results):
        """Up to two changes of wiring, starting from the two best circuits that differ. Returns the best result."""
        best, starts = pick(results), two_best(results)
        for _ in range(CHANGES):
            if best['good'] or not starts:
                break
            key = task, 'repair', starts
            found = self.kept.get(*key)
            if found is None:
                found = repair(self.b, task, starts)
                self.kept.put(found, *key)
            better = [r for r in found if r['good'] or r['loss'] < best['loss'] - 1e-6]
            if not better:
                break
            best, starts = better[0], [better[0]['netlist']]
        return best

    def loop(self, task, run=0, step=lambda *a: None):
        """The full loop. Returns the final design and what happened in each round."""
        seen, rounds, best = [], [], None
        for rnd in range(ROUNDS):
            answers = self.ask(task, run, rnd, tried=seen)
            step('answers', rnd)
            res = self.tried(task, [netlist(a) for a in answers], True)
            if not pick(res)['good']:
                step('repair', rnd)
            fixed = self.repaired(task, res)
            rounds.append({'answers': answers, 'tuned': res, 'repaired': fixed})
            best = pick([r for r in (best, fixed) if r])
            if best['good']:
                break
            pool = [r for x in rounds for r in (x['repaired'], *x['tuned'])]
            seen = [next(r for r in pool if r['netlist'] == n) for n in two_best(pool)]
        return best, rounds


def pick(res):
    return min(res, key=lambda r: (not r['good'], r['loss']))


def two_best(res):
    """The netlists of the two best circuits that differ and can be read."""
    return list(dict.fromkeys(r['netlist'] for r in sorted(res, key=lambda r: r['loss']) if r['loss'] < 90))[:2]


def one(d, task, run):
    try:
        first = d.ask(task, run, 0)
    finally:  # both are always needed, so both are put on the list at once
        plain = [netlist(a) for a in d.ask(task, run, 20, examples=0)]
    nets = [netlist(a) for a in first]
    raw, tuned = d.tried(task, nets, False), d.tried(task, nets, True)
    final = {'model alone, no examples': d.tried(task, plain[:1], False)[0], 'model alone': raw[0], 'best of 4, no tuning': pick(raw),
             '4 answers + tuning, no examples': pick(d.tried(task, plain, True)), 'one answer + tuning': tuned[0], '4 answers + tuning': pick(tuned)}
    best = d.repaired(task, tuned)
    final['4 answers + tuning + repair'] = best
    try:
        final['full loop'], rounds = d.loop(task, run)
    finally:  # as many extra answers and repairs, but without telling the model what went wrong; asked for at the same time
        extra = [] if best['good'] else d.ask(task, run, 10, n=ANSWERS * (ROUNDS - 1))
    for i in range(0, len(extra), ANSWERS):
        if not best['good']:
            best = pick([best, d.repaired(task, d.tried(task, [netlist(a) for a in extra[i:i + ANSWERS]], True))])
    final['same, no feedback'] = best
    return {'task': task['id'], 'run': run, 'rounds': rounds, 'final': graded(d, task, final)}


def only_loop(d, task, run):
    best, rounds = d.loop(task, run)
    return {'task': task['id'], 'run': run, 'rounds': rounds, 'final': graded(d, task, {'full loop': best})}


def graded(d, task, final):
    same = list(dict.fromkeys(r['netlist'] for r in final.values()))
    got = dict(zip(same, d.b.map('grade', [{'netlist': n, 'task': task} for n in same])))
    return {k: {'netlist': r['netlist'], 'thought_good': r['good'], 'change': r.get('change'), 'grade': got[r['netlist']]} for k, r in final.items()}


def baseline(d, task):
    """No AI: take the practice circuit whose request is worded most like this one."""
    ref = nearest(task, 1)[0]
    raw, tuned = d.tried(task, [ref['reference']], False)[0], d.tried(task, [ref['reference']], True)[0]
    out = {'copy the closest example': raw, 'copy + tuning': tuned, 'copy + tuning + repair': d.repaired(task, [tuned])}
    return {'task': task['id'], 'copied': ref['id'], 'final': graded(d, task, out)}


def main():
    what, which, model = sys.argv[1:4]
    if what == 'ask':  # several sets may share one turn on the card: "sealed,ready"
        for w in which.split(','):
            Notebook(HERE / 'answers' / f'{w}-{model}').fill()
        return
    book = Notebook(HERE / 'answers' / f'{which}-{model}')
    runs = int(sys.argv[4]) if len(sys.argv) > 4 else 1
    out = HERE / 'results' / f'{which}-{model}'
    out.mkdir(parents=True, exist_ok=True)
    T, waiting = [t for t in ready() if which == 'ready' or t['kind'] == 'low'] if which in ('ready', 'again') else list(tasks((which,)).values()), []
    with Bench() as b:
        d = Designer(b, book)

        def job(x):
            task, run = x
            path = out / f'{task["id"]}-{run}.json'
            if path.exists():
                return
            t0 = time.time()
            try:
                r = baseline(d, task) if run == 'copy' else only_loop(d, task, run) if which in ('ready', 'again') else one(d, task, run)
            except Waiting:
                waiting.append(path.stem)
                return
            tmp = path.with_suffix('.part')
            tmp.write_text(json.dumps(r), encoding='utf-8')
            tmp.replace(path)
            print(path.stem, f'{time.time() - t0:.0f}s', {k: v['grade']['passed'] for k, v in r['final'].items()}, flush=True)

        with ThreadPoolExecutor(3) as pool:
            list(pool.map(job, [(t, 'copy') for t in T] if model == 'copy' else [(t, r) for r in range(runs) for t in T]))
    if model != 'copy':
        (book.folder / 'wanted.json').write_text(json.dumps(book.wanted), encoding='utf-8')
        print(f'{len(waiting)} requests wait for {len(book.wanted)} answers', flush=True)
        sys.exit(3 if waiting else 0)


if __name__ == '__main__':
    main()
