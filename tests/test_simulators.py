"""Needs Docker and the simulator image; skipped without them. About a minute.   python -m unittest discover tests"""
import json
import subprocess
import unittest
from pathlib import Path

from cb.client import Bench
from cb.repair import repair

HERE = Path(__file__).resolve().parent.parent
TASKS = {t['id']: t for f in ('practice', 'sealed') for t in json.loads((HERE / f'tasks/{f}.json').read_text(encoding='utf-8'))}


def ready():
    try:
        return bool(subprocess.run(['docker', 'images', '-q', 'circuit-builder-sim'], capture_output=True, text=True).stdout.strip())
    except OSError:
        return False


@unittest.skipUnless(ready(), 'Docker or the simulator image is missing')
class Simulators(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = Bench().__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.b.__exit__()

    def grade(self, *jobs):
        return self.b.map('grade', [{'netlist': n, 'task': TASKS[t]} for t, n in jobs])

    def test_references_pass(self):
        for r in self.grade(*[(t, TASKS[t]['reference']) for t in ('p01', 'p04', 'p10', 's06', 's15')]):
            self.assertTrue(r['passed'], r['why'])

    def test_wrong_circuits_fail_where_they_should(self):
        swapped = 'R1 fb 0 1k\nR2 out fb 19k\nU1 fb in out OPAMP'
        for r, step in zip(self.grade(('p04', swapped.replace('19k', '18k')), ('p02', 'R1 in out 1k\nC1 out 0 1n'), ('p02', 'V1 out 0 1')), (('wakes up', 'target'), ('target',), ('readable',))):
            self.assertIn(r['failed_at'], step)

    def test_a_switch_must_switch_the_right_way_at_any_speed(self):
        wrong_way = 'R1 vcc r 130k\nR2 r 0 130k\nR3 in r 3.9k\nR4 out r 15k\nU1 in r out OPAMP\nC1 r 0 82n'
        one_speed = 'R1 vcc r 20k\nR2 r 0 20k\nR3 r 0 8.2meg\nU1 r in out OPAMP\nC99 in r 100n'
        for r in self.grade(('s13', wrong_way), ('s13', one_speed)):
            self.assertEqual(r['failed_at'], 'target')

    def test_current_pushed_into_a_pin_counts(self):
        self.assertEqual(self.grade(('s06', 'R1 in b 150\nQ1 vcc b out PNP\nR99 0 out 270'))[0]['failed_at'], 'target')

    def test_tuning_finds_values(self):
        r = self.b.map('try', [{'netlist': 'R1 in out 100k\nC1 out 0 1u', 'task': TASKS['p02'], 'tuned': True}])[0]
        self.assertTrue(r['good'], r)

    def test_repair_mends_a_filter_the_wrong_way_round(self):
        best = repair(self.b, TASKS['p02'], ['C1 in out 10n\nR1 out 0 10k'])[0]
        self.assertTrue(best['good'], best)


if __name__ == '__main__':
    unittest.main()
