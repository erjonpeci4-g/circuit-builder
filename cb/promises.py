"""What a request says in words and its first checks did not measure. Added on 29 December 2026, after the sealed test.

A review found two kinds of passing circuits that do not do what was asked. So every sentence of every request was read again and
compared with its checks. Rules:

- What the words promise literally (everything, never, whole range, upside down or not, which half, both directions) is measured.
- A filter's outermost limits must hold everywhere up to ten times further out. With an op-amp, what must be kept
  out stays out up to 100 kHz, and what must pass is checked no further than that.
- The solutions of the requests must pass, unchanged.

Two rules came later, from looking at designs that still passed: the pin limit of the LED driver, and "everywhere" instead of
one point further out (a filter was right at that point and had a peak behind it).

A third came with the second design round of the app's sharp filters: one was right at the measured frequencies and five times too
loud between two of them. "Everything" now covers that stretch too, but only for the sentences of the app. The sealed requests keep
the checks they were scored with.

first-scoring is the Git tag of the state before this file.
"""
import copy


def _name(f):
    return f'{f / 1000:g} kHz' if f >= 1000 else f'{f:g} Hz'


def _c(name, bench, m, lo=None, hi=None, unit='V', scale=None, **kw):
    if scale is None:
        scale = (hi - lo) / 2 if lo is not None and hi is not None else abs(hi or lo) * 0.1 or 0.1
    return {'name': name, 'bench': bench, 'm': m, 'min': lo, 'max': hi, 'unit': unit, 'scale': scale, **kw}


def _gain(f, lo, hi, bench=0, what='gain'):
    want = f'between {lo:g} and {hi:g} dB' if lo is not None and hi is not None else f'at least {lo:g} dB' if hi is None else f'at most {hi:g} dB'
    return _c(f'{what} at {_name(f)} {want}', bench, 'gain', lo, hi, 'dB', 3, f=f)


def _phase(kind, bench=0, f=1000, who=''):
    lo, hi, m, word = (170, 190, 'phase360', 'inverted') if kind == 'inverted' else (-10, 10, 'phase', 'not inverted')
    return _c(f'{word}: phase{who} at {_name(f)} between {lo} and {hi} degrees', bench, m, lo, hi, 'deg', 20, f=f)


def _range(f0, f1, lo, hi, bench, drive=None, what='gain'):
    """The limit must hold everywhere between two frequencies: a sweep, judged at its worst point."""
    want = f'between {lo:g} and {hi:g} dB' if lo is not None and hi is not None else f'at least {lo:g} dB' if hi is None else f'at most {hi:g} dB'
    return ({'kind': 'ac', 'dec': 40, 'f0': f0, 'f1': f1, 'ac': drive or {'in': 1}, 'watch': []},
            _c(f'{what} everywhere from {_name(f0)} to {_name(f1)} {want}', bench, 'worst', lo, hi, 'dB', 3, f=f0, f1=f1))


def _split(pairs):
    return [b for b, _ in pairs], [c for _, c in pairs]


def _further(t, low=True, high=True, end=None):
    """The outermost limits, everywhere up to ten times further out; unwanted signals up to 100 kHz where there is an op-amp."""
    c = sorted((c for c in t['checks'] if c['m'] == 'gain' and c['bench'] == 0), key=lambda c: c['f'])
    out, n = [], len(t['benches'])
    if low:
        out.append(_range(float(f'{c[0]["f"] / 10:.6g}'), c[0]['f'], c[0]['min'], c[0]['max'], n))
    if high:
        f = end or float(f'{c[-1]["f"] * 10:.6g}')
        if 'vcc' in t['ports']:
            f = 1e5 if c[-1]['min'] is None and not end else min(f, 1e5)
        if f > c[-1]['f']:
            out.append(_range(c[-1]['f'], f, c[-1]['min'], c[-1]['max'], n + len(out)))
    return _split(out)


def _tri(f, v1=5):
    return {'in': {'kind': 'triangle', 'v0': 0, 'v1': v1, 'f': f}}


def extra(t):
    """(new benches, new checks) for one request. A new bench gets the number after the existing ones."""
    k, new = t['kind'], len(t['benches'])
    if k in ('low-pass', 'high-pass', 'band-pass', 'second-order low-pass', 'second-order high-pass', 'active band-pass', 'notch', 'fourth-order low-pass'):
        return _further(t)
    if k in ('low', 'high'):  # the app's own sentences: "cuts everything above", "weakens everything below"
        benches, checks = _further(t)
        a, b = sorted((c for c in t['checks'] if c['m'] == 'gain'), key=lambda c: c['f'])[slice(1, 3) if k == 'low' else slice(0, 2)]
        bench, check = _range(a['f'], b['f'], None, a['max'] if k == 'low' else b['max'], new + len(benches))
        return [*benches, bench], [*checks, check]
    if k == 'all-pass':  # "the strength of every frequency unchanged"
        return _split([_range(10, 1e5, -0.4, 0.4, new)])
    if k == 'treble boost':  # "high notes": to the end of hearing
        return _further(t, end=20000)
    if k == 'integrator':  # "each frequency weaker in proportion", "never more than 200 times"
        never = _range(0.01, 1000, None, 46, new)
        return [never[0]], [_gain(300, 9.46, 11.46), _gain(10000, -21, -19), never[1]]
    if k == 'amplifier' and t['id'] == 's03':  # "without turning it upside down, evenly over the whole hearing range"
        even = _range(20, 20000, 39, 41, new)
        return [even[0]], [even[1], _phase('not inverted')]
    if k == 'buffer':  # "copy exactly"
        return [], [_phase('not inverted')]
    if k == 'mixer' and t['id'] == 'p07':  # "add": the sum of two equal signals is twice as big, their difference is nothing
        return [{'kind': 'ac', 'f': [1000], 'ac': {'in': 1, 'in2': 1}, 'watch': []}], [_gain(1000, 5.52, 6.52, new, 'gain for both together')]
    if k == 'mixer':  # "the result must be upside down": the second signal too
        return [], [_phase('inverted', 1, who=' from "in2"')]
    if k == 'difference amplifier':  # "ignore anything the two wires have in common"
        return _split([_range(50, 10000, None, -20, new, {'in': 1, 'in2': 1}, 'gain for what both share')])
    if k == 'comparator':  # "fully on above 1.5 V, fully off below"
        s = {'kind': 'dc', 'sweep': {'port': 'in', 'from': 0, 'to': 5, 'step': 1}, 'watch': []}
        return [s], [_c(f'output at most 0.5 V when the input is {v} V', new, 'v', None, 0.5, at=v) for v in (0, 1)] + \
                    [_c(f'output at least 4.5 V when the input is {v} V', new, 'v', 4.5, None, at=v) for v in (2, 5)]
    if k == 'peak detector':  # "follows its peak"
        return [], [_c('output never above 3.1 V', 0, 'max', None, 3.1, t0=0, t1=0.05)]
    if k == 'delay' and t['id'] == 's09':  # "keep the output low, then let it rise"
        return [], [_c('output stays at most 1 V during the first 50 ms', 0, 'max', None, 1, t0=0, t1=0.05), _c('output stays at least 4 V from 500 ms on', 0, 'min', 4, None, t0=0.5, t1=0.6)]
    if k == 'delay':  # "climb slowly", and stay
        ms = next(c for c in t['checks'] if c['m'] == 't_cross')
        x, stop = (ms['min'] + ms['max']) / 2, t['benches'][0]['stop']
        return [], [_c(f'output at most 1 V, {x / 10:.4g} ms after the input rises', 0, 'v_at', None, 1, t=x / 1e4), _c(f'output still at least 2.5 V, {stop * 1000:.4g} ms after the input rises', 0, 'v_at', 2.5, None, t=stop)]
    if k == 'Schmitt trigger':  # "goes low when the input rises past 3 V": the same for an input 20 times slower
        slow = {'kind': 'tran', 'stop': 0.8, 'step': 2e-4, 'wave': _tri(2.5), 'watch': ['in']}
        return [slow], [_c('output drops when a 20 times slower rising input is between 2.85 and 3.15 V', new, 'x_fall', 2.85, 3.15, t0=0.1),
                        _c('output returns when a 20 times slower falling input is between 1.85 and 2.15 V', new, 'x_rise', 1.85, 2.15, t0=0.1)]
    if k == 'constant current':  # "whatever the load"
        s = {'kind': 'dc', 'sweep': {'port': 'load', 'from': 100, 'to': 1000, 'step': 900, 'ref': 'RLOAD'}, 'watch': []}
        old = next(c for c in t['checks'] if c['m'] == 'iload')
        return [s], [{**old, 'name': 'current between 1.8 and 2.2 mA with a 1 kilohm load', 'bench': new, 'at': 1000}]
    if k == 'limiter':  # "never", "in either direction"
        return [], [_c('output never above 0.9 V for any input from -5 to 5 V', 0, 'max', None, 0.9, t0=-5.01, t1=5.01), _c('output never below -0.9 V for any input from -5 to 5 V', 0, 'min', -0.9, None, t0=-5.01, t1=5.01),
                    _c('output between -0.21 and -0.17 V when the input is -0.2 V', 0, 'v', -0.21, -0.17, at=-0.2)]
    if k == 'LED driver' and 'in' in t['ports']:  # "the pin can only give 0.5 mA": pushing current into it is no way around that
        return [], [_c(f'pushes at most 0.5 mA into "in" when it is {v} V', 0, 'iin', -0.5, None, 'mA', 0.1, at=v) for v in (0, 3.3)] + \
                   [_c('takes at most 0.5 mA from "in" when it is 0 V', 0, 'iin', None, 0.5, 'mA', 0.1, at=0)]
    if k == 'precision rectifier':  # "keep only the positive half, and give zero during the negative half"
        return [], [_c('output between 0.18 and 0.22 V at the top of the wave', 0, 'v_at', 0.18, 0.22, t=0.00225), _c('output between -0.02 and 0.02 V at the bottom of the wave', 0, 'v_at', -0.02, 0.02, t=0.00275)]
    return [], []


def complete(task):
    """The request with everything its words promise among the checks. Doing it twice changes nothing."""
    if task.get('complete'):
        return task
    t = copy.deepcopy(task)
    benches, checks = extra(t)
    t['benches'] += benches
    t['checks'] += checks
    for c in checks:
        b = t['benches'][c['bench']]
        if b['kind'] == 'ac' and 'f' in b and c['f'] not in b['f']:
            b['f'] = sorted([*b['f'], c['f']])
    t['complete'] = True
    return t
