"""Needs nothing but Python.   python -m unittest discover tests"""
import json
import unittest
from pathlib import Path

from cb import custom, propose, repair
from cb.promises import complete
from cb.parts import VALUES, BadCircuit, check, parse, rounded, text

HERE = Path(__file__).resolve().parent.parent
TASKS = {t['id']: t for f in ('practice', 'sealed') for t in json.loads((HERE / f'tasks/{f}.json').read_text(encoding='utf-8'))}


class Parts(unittest.TestCase):
    def test_every_reference_can_be_read_and_uses_buyable_values(self):
        for t in TASKS.values():
            check(parse(t['reference']), t)

    def test_simulator_commands_are_refused(self):
        for bad in ('.control\nshell dir\n.endc', '.include /etc/passwd', 'V1 in 0 5', 'B1 out 0 V=1', 'R1 in out {1k}', 'R1 in out 1k\n.end\nE1 out 0 in 0 1'):
            with self.assertRaises(BadCircuit, msg=bad):
                parse(bad)

    def test_values(self):
        self.assertAlmostEqual(parse('R1 a b 4.7k')[0].value, 4700)
        self.assertAlmostEqual(parse('R1 a b 1M')[0].value, 1e6)
        self.assertAlmostEqual(parse('C1 a b 100n')[0].value, 1e-7)
        self.assertIn(rounded(parse('R1 a b 5k'))[0].value, VALUES['R'])

    def test_text_and_back(self):
        for t in TASKS.values():
            self.assertEqual(parse(text(parse(t['reference']))), parse(t['reference']))

    def test_loose_ends_are_refused(self):
        t = TASKS['p02']
        for bad in ('R1 in x 1k\nC1 out 0 1n', 'C1 in out 1n\nC2 out x 1n\nC3 x 0 1n\nR1 y in 1k'):
            with self.assertRaises(BadCircuit):
                check(parse(bad), t)


    def test_an_op_amp_needs_a_supply(self):
        with self.assertRaises(BadCircuit):
            check(parse('U1 in out out OPAMP\nR1 in out 10\nC1 out 0 3.3u'), TASKS['s02'])


class Saved(unittest.TestCase):
    """The published score is the corrected one, and it follows from the saved designs."""

    def test_every_request_is_complete(self):
        for t in [*TASKS.values(), *custom.ready()]:
            self.assertTrue(t['complete'])
            self.assertEqual(complete(t), t)

    def test_every_saved_design_was_graded_again_unchanged(self):
        for f in (HERE / 'results').glob('sealed-*/*.json'):
            old, new = [json.loads(p.read_text(encoding='utf-8'))['final'] for p in (f, HERE / 'results' / 'regraded' / f.parent.name / f.name)]
            self.assertEqual({k: (v['netlist'], v['grade']['passed']) for k, v in old.items()}, {k: (v['netlist'], v['passed_first_scoring']) for k, v in new.items()})

    def test_scores(self):
        new, first = [json.loads((HERE / f'results/{p}score-sealed-qwen3.5-4b.json').read_text(encoding='utf-8'))['full loop']['share'] for p in ('', 'first-')]
        self.assertEqual((round(new * 54), round(first * 54)), (22, 28))


class Repair(unittest.TestCase):
    def test_a_swapped_op_amp_is_among_the_changes(self):
        t = TASKS['p04']
        good = parse(t['reference'])
        broken = text(tuple(p if p.kind != 'U' else type(p)(p.ref, p.kind, (p.nodes[1], p.nodes[0], p.nodes[2]), p.value) for p in good))
        self.assertIn(repair.shape(good), {repair.shape(parse(n)) for _, n in repair.neighbours(broken, t)})

    def test_every_change_is_a_valid_new_circuit(self):
        for t in TASKS.values():
            first = repair.shape(parse(t['reference']))
            for _, n in repair.neighbours(t['reference'], t):
                check(parse(n), t)
                self.assertNotEqual(repair.shape(parse(n)), first)


class Asking(unittest.TestCase):
    def test_reading_answers(self):
        self.assertEqual(propose.netlist('Some words\n```spice\nR1 in + 1k\nU1 + - out OPAMP\n```'), 'R1 in plus 1k\nU1 plus minus out OPAMP')
        self.assertEqual(propose.netlist('R1 in out 1k'), 'R1 in out 1k')

    def test_the_prompt_never_holds_the_answer(self):
        for t in TASKS.values():
            self.assertNotIn(t['reference'], json.dumps(propose.messages(t))[1:-1].replace('\\n', '\n'))
            self.assertNotIn(t['id'], [e['id'] for e in propose.nearest(t, 2)])

    def test_sealed_requests_are_never_used_as_examples(self):
        self.assertTrue(all(p['id'].startswith('p') for p in propose.PRACTICE))


class Custom(unittest.TestCase):
    def test_ready_requests(self):
        self.assertEqual(len({t['id'] for t in custom.ready()}), 29)

    def test_numbers_out_of_range(self):
        for kind, x in (('low', 0), ('amp', 1e9), ('volt', float('nan')), ('tone', '1000')):
            with self.assertRaises(ValueError):
                custom.task(kind, x)


class Library(unittest.TestCase):
    """The designs that ship with the app are real results, and every claim on the page is in the file."""

    def setUp(self):
        self.lib = HERE / 'app' / 'library'
        self.index = json.loads((self.lib / 'index.json').read_text(encoding='utf-8'))

    def test_every_design_opens(self):
        self.assertEqual(len(self.index['tests']), 18)
        for t in self.index['tests'] + self.index['ready'] + self.index['examples']:
            r = json.loads((self.lib / f'{t["id"]}.json').read_text(encoding='utf-8'))
            if 'passed' in t:
                self.assertEqual(t['passed'], r['grade']['passed'])
            if r['grade']['passed']:
                self.assertTrue(all(c['ok'] for c in r['grade']['ngspice'] + r['grade']['xyce'] + r['grade']['agreement']))
                self.assertGreaterEqual(r['grade']['copies_ok'], 95)
            if r.get('board', {}).get('ok'):
                self.assertEqual((r['board']['errors'], r['board']['unconnected']), (0, 0))
                for f in ('board.png', 'front.svg', 'back.svg', 'board.zip'):
                    self.assertTrue((self.lib / f'{t["id"]}-{f}').exists())


if __name__ == '__main__':
    unittest.main()
