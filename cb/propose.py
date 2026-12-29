"""What the language model is asked, and how its answer is read."""
import json
import math
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
PRACTICE = json.loads((HERE / 'tasks/practice.json').read_text(encoding='utf-8'))

RULES = '''You design small low-voltage analog circuits. Answer with two or three short sentences of reasoning, including the formula you use for the values, then the circuit in one ``` block.

One part per line:
R1 a b 10k        resistor between points a and b
C1 a b 100n       capacitor
D1 a b 1N4148     diode, current flows from a to b
Q1 c b e NPN      transistor: collector, base, emitter (NPN or PNP)
U1 p m out OPAMP  op-amp: + input, - input, output (its power pins are connected for you)

Fixed points: 0 is ground; "out" is the output; use only the other fixed points listed in the request. Invent names for inner points; each must join at least two parts. Do not write voltage sources, loads or commands: they are already there. For feedback that keeps an op-amp stable, the resistor from the output goes back to the - input.'''

WHAT = {'in': 'in (input signal)', 'in2': 'in2 (second input signal)', 'vcc': 'vcc (+{} V supply)', 'vee': 'vee ({} V supply)'}
PART_NAMES = {'R': 'resistors', 'C': 'capacitors', 'Q': 'transistors', 'D': 'diodes', 'U': 'op-amps'}


def request(t):
    points = ', '.join(WHAT[p].format(t['supply'].get(p)) for p in t['ports'])
    allowed = ', '.join(PART_NAMES[k] for k in t.get('only', 'RCQDU') if k != 'U' or 'vcc' in t['ports'])
    lines = '\n'.join(f'- {c["name"]}' for c in t['checks'])
    given = {'RLOAD': 'a load of {} ohm', 'DLED': 'the LED'}
    there = [f'{given[g["ref"]].format(int(g["value"])) if g["kind"] == "R" else given[g["ref"]]} between {g["nodes"][0]} and {g["nodes"][1]}' for g in t['given'] if g['ref'] in given]
    return (f'{t["title"]}. {t["story"]}\nFixed points: {points}, out, 0\nAlready connected: {"; ".join(there) or "nothing"}\n'
            f'Allowed parts: {allowed}, at most {t["max_parts"]}\nRequirements:\n{lines}')


def words(t):
    w = re.findall(r'[a-z]+|\d+', (t['title'] + ' ' + t['story'] + ' ' + ' '.join(c['name'] for c in t['checks'])).lower())
    return Counter(w)


def nearest(t, k):
    """The k practice requests whose wording is closest (cosine of tf-idf), never the request itself."""
    pool = [p for p in PRACTICE if p['id'] != t['id']]
    df = Counter(w for p in pool for w in words(p))

    def vec(x):
        v = {w: (1 + math.log(n)) * math.log((1 + len(pool)) / (1 + df[w])) for w, n in words(x).items()}
        size = math.sqrt(sum(a * a for a in v.values())) or 1
        return {w: a / size for w, a in v.items()}

    q = vec(t)
    return sorted(pool, key=lambda p: -sum(q.get(w, 0) * a for w, a in vec(p).items()))[:k]


def messages(t, examples=2, tried=()):
    out = [{'role': 'system', 'content': RULES}]
    for e in reversed(nearest(t, examples)) if examples else []:
        out += [{'role': 'user', 'content': request(e)}, {'role': 'assistant', 'content': f'{e["how"]}\n```\n{e["reference"]}\n```'}]
    ask = request(t)
    if tried:
        ask += '\n\nThese circuits were already tried. Their part values were tuned by a computer, so a requirement that is still not met needs a different way of connecting the parts, not other values.'
        for r in tried:
            ask += f'\n\n```\n{r["netlist"].strip()[:700]}\n```\n' + '\n'.join(r['lines']) + (f'\nProblem: {r["note"]}' if r['note'] else '')
        ask += '\n\nWork out why, then connect the parts differently.'
    return out + [{'role': 'user', 'content': ask}]


def netlist(answer):
    """The last code block, or the lines that look like parts."""
    blocks = re.findall(r'```[a-z]*\n(.*?)(?:```|$)', answer, re.S | re.I)
    body = blocks[-1] if blocks else answer
    if not blocks:
        body = '\n'.join(l for l in body.splitlines() if re.match(r'\s*[RCDQUX]\w*\s+\S+\s+\S+\s+\S+', l, re.I))
    # "+" and "-" are common names for the two op-amp inputs, but not names a simulator accepts
    return re.sub(r'(?<=\s)([+-])(?=\s)', lambda m: 'plus' if m[1] == '+' else 'minus', body.strip())
