"""The sentences the app offers. Each turns one typed number into a full request with measurable requirements."""
import math

from .tasks_source import PM5, STEP5, ac, chk, gain, load, sweep, tran

KINDS = {
    'low': {'say': 'lets slow signals through and cuts everything above', 'unit': 'Hz', 'min': 20, 'max': 20000, 'ready': [100, 300, 1000, 3000, 10000]},
    'high': {'say': 'lets fast signals through and weakens everything below', 'unit': 'Hz', 'min': 20, 'max': 20000, 'ready': [50, 100, 300, 1000, 3000]},
    'amp': {'say': 'makes a small signal bigger, by a factor of', 'unit': 'times', 'min': 2, 'max': 50, 'ready': [2, 5, 10, 20, 50]},
    'volt': {'say': 'turns a 5 volt supply into a steady', 'unit': 'V', 'min': 0.5, 'max': 4.5, 'ready': [1, 1.8, 2.5, 3.3, 4]},
    'tone': {'say': 'makes a repeating wave by itself, with a frequency of', 'unit': 'Hz', 'min': 20, 'max': 5000, 'ready': [100, 440, 1000, 2000]},
    'delay': {'say': 'waits before it switches on, for', 'unit': 'ms', 'min': 1, 'max': 1000, 'ready': [5, 10, 50, 100, 500]},
}


def hz(f):
    return f'{f / 1000:g} kHz' if f >= 1000 else f'{f:g} Hz'


def task(kind, x):
    k = KINDS[kind]
    if not (isinstance(x, (int, float)) and math.isfinite(x) and k['min'] <= x <= k['max']):
        raise ValueError(f'choose a number between {k["min"]:g} and {k["max"]:g} {k["unit"]}')
    x = float(f'{x:.4g}')
    t = {'id': f'{kind}-{x:g}', 'group': 'your request', 'supply': {}, 'given': load(10e3), 'max_parts': 10}
    if kind == 'low':
        t |= {'title': f'Cut everything above {hz(x)}', 'story': f'Pass everything well below {hz(x)} untouched and cut sharply above it, twice as steeply as a simple filter.',
              'ports': ['in', 'vcc', 'vee'], 'supply': PM5, 'benches': [ac(x / 10, x, 4 * x)], 'checks': [gain(0, x / 10, -0.3, 0.3), gain(0, x, -4, -2), gain(0, 4 * x, None, -22)]}
    elif kind == 'high':
        t |= {'title': f'Weaken everything below {hz(x)}', 'story': f'Remove slow signals below {hz(x)} and pass everything faster. A simple gentle filter is enough.', 'given': load(1e6), 'max_parts': 6,
              'ports': ['in'], 'benches': [ac(x / 10, x, 15 * x)], 'checks': [gain(0, x / 10, None, -18.5), gain(0, x, -3.8, -2.2), gain(0, 15 * x, -0.4, 0.1)]}
    elif kind == 'amp':
        g = 20 * math.log10(x)
        t |= {'title': f'Make a signal {x:g} times bigger', 'story': f'Amplify a small signal {x:g} times without turning it upside down.', 'ports': ['in', 'vcc', 'vee'], 'supply': PM5,
              'benches': [ac(10, 1000)], 'checks': [gain(0, 10, round(g - 0.4, 2), round(g + 0.4, 2)), gain(0, 1000, round(g - 0.4, 2), round(g + 0.4, 2)),
                                                   chk('not inverted: phase at 1 kHz between -10 and 10 degrees', 0, 'phase', -10, 10, 'deg', 20, f=1000)]}
    elif kind == 'volt':
        lo, hi = round(x * 0.975, 3), round(x * 1.025, 3)
        t |= {'title': f'{x:g} V from a 5 V supply', 'story': f'Make a steady {x:g} V from a 5 V supply for a sensor input that behaves like 100 kilohm to ground.', 'given': load(100e3), 'max_parts': 6,
              'ports': ['vcc'], 'supply': {'vcc': 5}, 'benches': [sweep('vcc', 5, 5, 1)], 'checks': [chk(f'output between {lo:g} and {hi:g} V', 0, 'v', lo, hi, at=5), chk('draws at most 1 mA from the supply', 0, 'isupply', None, 1, 'mA', 0.3, at=5)]}
    elif kind == 'tone':
        n = 20 / x
        t |= {'title': f'Make a {hz(x)} wave from nothing', 'story': f'Produce a repeating {hz(x)} wave with no input at all.', 'ports': ['vcc', 'vee'], 'supply': PM5, 'bistable': True,
              'benches': [tran(n, n / 4000, {}, uic=True)], 'checks': [chk(f'repeats between {0.85 * x:.4g} and {1.15 * x:.4g} times a second', 0, 'freq', 0.85 * x, 1.15 * x, 'Hz', t0=0.4 * n, t1=n),
                                                                       chk('swings at least 6 V from top to bottom', 0, 'pp', 6, None, scale=3, t0=0.4 * n, t1=n)]}
    else:
        t |= {'title': f'Wait {x:g} ms before switching', 'story': f'When 5 V arrives at the input, the output should climb slowly and pass 2.5 V after {x:g} ms.', 'given': load(1e6), 'max_parts': 6,
              'ports': ['in'], 'benches': [tran(x / 200, x / 1e6 * 2, STEP5)], 'checks': [chk(f'output passes 2.5 V between {0.9 * x:.4g} and {1.1 * x:.4g} ms after the input rises', 0, 't_cross', 0.9 * x, 1.1 * x, 'ms', level=2.5)]}
    t['kind'] = kind
    return t


def ready():
    return [task(k, x) for k, v in KINDS.items() for x in v['ready']]
