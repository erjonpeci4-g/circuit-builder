"""Turns simulator curves into the numbers the request talks about, and into one score the tuner can lower."""
import math

import numpy as np


FAR = 1e4  # nothing measurable counts as this far off; a lower limit would leave the tuner on flat ground


def _window(r, c):
    keep = (r['x'] >= c.get('t0', 0)) & (r['x'] <= c.get('t1', 1e9))
    return r['x'][keep], r['out'][keep].real


def _crossings(t, v, level, rising):
    a, b = v[:-1], v[1:]
    hit = np.nonzero((a < level) & (b >= level) if rising else (a > level) & (b <= level))[0]
    return t[hit] + (level - a[hit]) / (b[hit] - a[hit]) * (t[hit + 1] - t[hit])


def value(c, r):
    """One measured number, or nan when it does not exist (for example no oscillation)."""
    if r is None:
        return math.nan
    m = c['m']
    if m in ('gain', 'phase', 'phase360', 'zin'):
        i = int(np.argmin(np.abs(np.log(r['x'] / c['f']))))
        if m == 'zin':
            return float(1 / max(abs(r['VS_in'][i]), 1e-15) / 1000)
        z = r['out'][i]
        if m == 'gain':
            return 20 * math.log10(max(abs(z), 1e-12))
        deg = math.degrees(np.angle(z))
        return deg % 360 if m == 'phase360' else deg
    if m == 'worst':  # over the whole sweep, the point furthest from what is allowed
        g = 20 * np.log10(np.maximum(np.abs(r['out']), 1e-12))
        if c['min'] is None:
            return float(g.max())
        return float(g.min() if c['max'] is None else g[np.argmax(np.abs(g - (c['min'] + c['max']) / 2))])
    if m in ('v', 'isupply', 'iin', 'iload', 'sense'):
        i = int(np.argmin(np.abs(r['x'] - c['at'])))
        if m == 'v':
            return float(r['out'][i])
        if m == 'isupply':
            return float(-r['VS_vcc'][i] * 1000)
        if m == 'iin':
            return float(-r['VS_in'][i] * 1000)
        if m == 'iload':
            return float((c['from_'] - r['out'][i]) / c['at'] * 1000)
        side = r['ledk'][i] if 'ledk' in r else c['from_'] - r['leda'][i]
        return float(side / c['ohm'] * 1000)
    t, v = _window(r, c)
    if len(t) < 3:
        return math.nan
    if m == 'min':
        return float(v.min())
    if m == 'max':
        return float(v.max())
    if m == 'pp':
        return float(v.max() - v.min())
    if m == 'mean':
        return float(np.sum((v[1:] + v[:-1]) / 2 * np.diff(t)) / (t[-1] - t[0]))
    if m == 'v_at':
        return float(np.interp(c['t'], t, v))
    if m == 't_cross':
        x = _crossings(t, v, c['level'], True)
        return float(x[0] * 1000) if len(x) else math.nan
    if m == 'freq':
        x = _crossings(t, v, (v.max() + v.min()) / 2, True)
        return float((len(x) - 1) / (x[-1] - x[0])) if len(x) > 2 and v.max() - v.min() > 0.05 else math.nan
    if m in ('x_rise', 'x_fall'):
        # the input at the moment the output switches. The output must fall while the input rises, and rise while it
        # falls, every time; of several switching points the one furthest from the wanted value counts
        x = _crossings(t, v, (v.max() + v.min()) / 2, m == 'x_rise')
        if not len(x) or v.max() - v.min() <= 0.5:
            return math.nan
        near = (r['x'][-1] - r['x'][0]) * 1e-4
        climbs = np.interp(x + near, r['x'], r['in']) > np.interp(x - near, r['x'], r['in'])
        if (climbs == (m == 'x_rise')).any():
            return math.nan
        at = np.interp(x, r['x'], r['in'])
        return float(at[np.argmax(np.abs(at - (c['min'] + c['max']) / 2))])
    raise ValueError(m)


def met(c, v):
    return not math.isnan(v) and (c['min'] is None or v >= c['min']) and (c['max'] is None or v <= c['max'])


def miss(c, v):
    """0 in the middle of the allowed range, 1 at its edge, more outside. One-sided limits reach 0 one scale inside."""
    if math.isnan(v):
        return FAR
    lo, hi, s = c['min'], c['max'], c['scale']
    if lo is not None and hi is not None:
        d = abs(v - (lo + hi) / 2) / ((hi - lo) / 2)
    else:
        d = 1 + ((lo - v) if hi is None else (v - hi)) / s
    return min(max(d, 0.0), FAR)
