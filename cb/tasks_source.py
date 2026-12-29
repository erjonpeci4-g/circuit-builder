"""The circuit requests, written for this project. python -m cb.tasks_source writes tasks/practice.json and tasks/sealed.json.

Practice requests may be used for examples, settings and debugging. Sealed ones are only for the final score.
Half of the sealed set is a kind of circuit that never appears in practice (group "new kind").
"""
import json
from pathlib import Path

from .promises import complete

PM5 = {'vcc': 5, 'vee': -5}


def ac(*f, **drive):
    return {'kind': 'ac', 'f': list(f), 'ac': drive or {'in': 1}}


def sweep(port, a, b, step, **kw):
    return {'kind': 'dc', 'sweep': {'port': port, 'from': a, 'to': b, 'step': step, **kw}}


def tran(stop, step, wave, **kw):
    return {'kind': 'tran', 'stop': stop, 'step': step, 'wave': wave, **kw}


def gain(bench, f, lo=None, hi=None):
    n = f'{f / 1000:g} kHz' if f >= 1000 else f'{f:g} Hz'
    want = f'between {lo:g} and {hi:g} dB' if lo is not None and hi is not None else f'at least {lo:g} dB' if hi is None else f'at most {hi:g} dB'
    return {'name': f'gain at {n} {want}', 'bench': bench, 'm': 'gain', 'f': f, 'min': lo, 'max': hi, 'unit': 'dB', 'scale': 3}


def chk(name, bench, m, lo=None, hi=None, unit='V', scale=None, **kw):
    if scale is None:
        scale = (hi - lo) / 2 if lo is not None and hi is not None else abs(hi or lo) * 0.1 or 0.1
    return {'name': name, 'bench': bench, 'm': m, 'min': lo, 'max': hi, 'unit': unit, 'scale': scale, **kw}


def load(ohm):
    return [{'ref': 'RLOAD', 'kind': 'R', 'nodes': ['out', '0'], 'value': ohm}]


T = []


def add(id, kind, title, story, ports, benches, checks, ref, supply=None, given=(), group='practice', **kw):
    T.append({'id': id, 'kind': kind, 'group': group, 'title': title, 'story': story, 'ports': ports.split(), 'supply': supply or {},
              'given': list(given), 'benches': benches, 'checks': checks, 'reference': ref.strip(), **kw})


STEP5 = {'in': {'kind': 'step', 'v0': 0, 'v1': 5, 't0': 0, 'rise': 1e-6}}

# ---------------------------------------------------------------- practice
add('p01', 'divider', '3.3 V from a 5 V supply', 'Make a steady 3.3 V from a 5 V supply for a sensor input that behaves like 100 kilohm to ground.',
    'vcc', [sweep('vcc', 5, 5, 1)],
    [chk('output between 3.23 and 3.37 V', 0, 'v', 3.23, 3.37, at=5), chk('draws at most 1 mA from the supply', 0, 'isupply', None, 1, 'mA', 0.3, at=5)],
    'R1 vcc out 5.1k\nR2 out 0 11k', {'vcc': 5}, load(100e3), max_parts=6)
add('p02', 'low-pass', 'Cut everything above 1 kHz', 'Pass slow signals and weaken everything above 1 kHz. A simple gentle filter is enough.',
    'in', [ac(100, 1000, 10000)], [gain(0, 100, -0.4, 0.1), gain(0, 1000, -3.8, -2.2), gain(0, 10000, None, -18.5)],
    'R1 in out 16k\nC1 out 0 10n', None, load(1e6), max_parts=6)
add('p03', 'high-pass', 'Remove rumble below 300 Hz', 'Remove slow rumble below 300 Hz and pass everything faster. A simple gentle filter is enough.',
    'in', [ac(30, 300, 5000)], [gain(0, 30, None, -18.5), gain(0, 300, -3.8, -2.2), gain(0, 5000, -0.4, 0.1)],
    'C1 in out 10n\nR1 out 0 56k', None, load(1e6), max_parts=6)
add('p04', 'amplifier', 'Make a signal 20 times bigger', 'Amplify a small signal 20 times without turning it upside down.',
    'in vcc vee', [ac(10, 1000)], [gain(0, 10, 25.6, 26.4), gain(0, 1000, 25.6, 26.4), chk('not inverted: phase at 1 kHz between -10 and 10 degrees', 0, 'phase', -10, 10, 'deg', 20, f=1000)],
    'U1 in fb out OPAMP\nR1 fb 0 1k\nR2 out fb 18k\nR3 fb 0 18k', PM5, load(10e3), max_parts=8)
add('p05', 'inverting amplifier', 'Flip a signal and make it 10 times bigger', 'Amplify a signal 10 times and turn it upside down. The input must look like about 10 kilohm to whatever drives it.',
    'in vcc vee', [ac(1000)], [gain(0, 1000, 19.6, 20.4), chk('inverted: phase at 1 kHz between 170 and 190 degrees', 0, 'phase360', 170, 190, 'deg', 20, f=1000),
                               chk('input resistance at 1 kHz between 9 and 11 kilohm', 0, 'zin', 9, 11, 'kohm', f=1000)],
    'R1 in m 10k\nR2 m out 100k\nU1 0 m out OPAMP', PM5, load(10e3), max_parts=8)
add('p06', 'second-order low-pass', 'Cut sharply above 1 kHz', 'Pass everything well below 1 kHz untouched and cut sharply above it, twice as steeply as a simple filter.',
    'in vcc vee', [ac(100, 1000, 4000)], [gain(0, 100, -0.3, 0.3), gain(0, 1000, -4, -2), gain(0, 4000, None, -22)],
    'R1 in a 16k\nR2 a p 16k\nC1 a out 15n\nC2 p 0 6.8n\nU1 p out out OPAMP', PM5, load(10e3), max_parts=10)
add('p07', 'mixer', 'Mix two signals equally', 'Add two signals together at equal strength. The result may be upside down.',
    'in in2 vcc vee', [ac(1000), ac(1000, in2=1)],
    [{**gain(0, 1000, -0.4, 0.4), 'name': 'gain from "in" at 1 kHz between -0.4 and 0.4 dB'}, {**gain(1, 1000, -0.4, 0.4), 'name': 'gain from "in2" at 1 kHz between -0.4 and 0.4 dB'}],
    'R1 in m 10k\nR2 in2 m 10k\nR3 m out 10k\nU1 0 m out OPAMP', PM5, load(10e3), max_parts=10, must_use=['in', 'in2'])
add('p08', 'LED driver', 'Light an LED at 10 mA from 5 V', 'Light a red LED from a 5 V supply at a safe 10 mA. The LED is already wired from "out" to ground.',
    'vcc', [sweep('vcc', 5, 5, 1)], [chk('LED current between 9 and 11 mA', 0, 'sense', 9, 11, 'mA', at=5, ohm=1)],
    'R1 vcc out 300', {'vcc': 5}, [{'ref': 'DLED', 'kind': 'D', 'nodes': ['out', 'ledk'], 'value': 'LED'}, {'ref': 'RSENSE', 'kind': 'R', 'nodes': ['ledk', '0'], 'value': 1.0}],
    watch=['ledk'], max_parts=4)
add('p09', 'buffer', 'Protect a weak signal from a heavy load', 'Copy a signal exactly while barely loading its source, and drive a 1 kilohm load.',
    'in vcc vee', [ac(1000)], [gain(0, 1000, -0.3, 0.3), chk('input resistance at 1 kHz at least 500 kilohm', 0, 'zin', 500, None, 'kohm', 200, f=1000)],
    'U1 in out out OPAMP\nR1 in 0 1meg', PM5, load(1e3), max_parts=6)
add('p10', 'transistor amplifier', 'Amplify 10 times with one transistor', 'Amplify a small signal about 10 times from a 9 V battery without any op-amp. Being upside down is fine.',
    'in vcc', [ac(1000), sweep('vcc', 9, 9, 1)], [gain(0, 1000, 18, 22), chk('output rests between 3 and 7 V', 1, 'v', 3, 7, at=9)],
    'R1 vcc b 82k\nR2 b 0 11k\nC1 in b 1u\nQ1 out b e NPN\nR3 vcc out 5.6k\nR4 e 0 510', {'vcc': 9}, load(100e3), max_parts=10, only='RCQD')
add('p11', 'band-pass', 'Keep only the voice band', 'Keep the middle of the voice band around 1 kHz and weaken both low rumble and high hiss, using only resistors and capacitors.',
    'in', [ac(100, 1000, 10000)], [gain(0, 100, None, -8.5), gain(0, 1000, -3.5, 0), gain(0, 10000, None, -8.5)],
    'C1 in a 47n\nR1 a 0 11k\nR2 a out 110k\nC2 out 0 470p', None, load(10e6), max_parts=8, only='RC')
add('p12', 'comparator', 'Alarm when a voltage passes 1.5 V', 'Switch the output fully on when the input is above 1.5 V and fully off when it is below.',
    'in vcc', [sweep('in', 1.4, 1.6, 0.1)], [chk('output at most 0.5 V when the input is 1.4 V', 0, 'v', None, 0.5, scale=1, at=1.4), chk('output at least 4.5 V when the input is 1.6 V', 0, 'v', 4.5, None, scale=1, at=1.6)],
    'R1 vcc r 24k\nR2 r 0 10k\nR3 r 0 750k\nU1 in r out OPAMP', {'vcc': 5}, load(10e3), max_parts=8, dc={'in': 1.0}, must_use=['in'])
add('p13', 'level shifter', 'Move a +/-1 V signal up to 0.5 to 2.5 V', 'A sensor swings between -1 V and +1 V, but the next chip only accepts positive voltages. Add 1.5 V and keep the size the same.',
    'in vcc vee', [sweep('in', -1, 1, 1)], [chk('output between 0.4 and 0.6 V when the input is -1 V', 0, 'v', 0.4, 0.6, at=-1), chk('output between 1.4 and 1.6 V when the input is 0 V', 0, 'v', 1.4, 1.6, at=0), chk('output between 2.4 and 2.6 V when the input is 1 V', 0, 'v', 2.4, 2.6, at=1)],
    'R1 in p 30k\nR2 vcc p 100k\nU1 p m out OPAMP\nR3 m 0 10k\nR4 out m 3k', PM5, load(10e3), max_parts=10)
add('p14', 'peak detector', 'Turn a 1 kHz tone into a steady voltage', 'Turn a 1 kHz tone with 3 V peaks into a steady positive voltage that follows its peak.',
    'in', [tran(0.05, 5e-6, {'in': {'kind': 'sine', 'amp': 3, 'f': 1000}})],
    [chk('output never below 2 V after 40 ms', 0, 'min', 2, None, scale=0.5, t0=0.04, t1=0.05), chk('ripple at most 0.1 V after 40 ms', 0, 'pp', None, 0.1, scale=0.1, t0=0.04, t1=0.05)],
    'D1 in out 1N4148\nC1 out 0 1u', None, load(100e3), max_parts=6, only='RCD')
add('p15', 'delay', 'Wait 10 ms before switching', 'When 5 V arrives at the input, the output should climb slowly and pass 2.5 V after 10 ms.',
    'in', [tran(0.05, 2e-5, STEP5)], [chk('output passes 2.5 V between 9 and 11 ms after the input rises', 0, 't_cross', 9, 11, 'ms', level=2.5)],
    'R1 in out 15k\nC1 out 0 1u\nR2 in out 330k', None, load(1e6), max_parts=6)
add('p16', 'treble boost', 'Boost the treble 10 times, leave the bass', 'Leave low notes alone and make high notes 10 times stronger.',
    'in vcc vee', [ac(50, 10000)], [gain(0, 50, -0.5, 1), gain(0, 10000, 19, 20.6)],
    'U1 in m out OPAMP\nR1 out m 9.1k\nR2 m g 1k\nC1 g 0 100n', PM5, load(10e3), max_parts=10)
add('p17', 'light sensor amplifier', 'Turn a tiny sensor current into a voltage', 'A light sensor pushes 0 to 20 microamps into "in". Turn every 10 microamps into -1 V.',
    'in vcc vee', [sweep('in', 0, 20e-6, 10e-6)], [chk('output between -0.05 and 0.05 V with no current', 0, 'v', -0.05, 0.05, at=0), chk('output between -1.04 and -0.96 V at 10 microamps', 0, 'v', -1.04, -0.96, at=10e-6), chk('output between -2.08 and -1.92 V at 20 microamps', 0, 'v', -2.08, -1.92, at=20e-6)],
    'U1 0 in out OPAMP\nR1 in out 100k\nC1 in out 10p', PM5, load(10e3), max_parts=8, current_ports=['in'], must_use=['in'])
add('p18', 'oscillator', 'Make a 1 kHz tone from nothing', 'Produce a repeating 1 kHz wave with no input at all.',
    'vcc vee', [tran(0.02, 5e-6, {}, uic=True)], [chk('repeats between 850 and 1150 times a second', 0, 'freq', 850, 1150, 'Hz', t0=0.008, t1=0.02), chk('swings at least 6 V from top to bottom', 0, 'pp', 6, None, scale=3, t0=0.008, t1=0.02)],
    'U1 p m out OPAMP\nR1 out p 10k\nR2 p 0 10k\nR3 out m 4.7k\nC1 m 0 100n', PM5, load(10e3), max_parts=10, bistable=True)

# ---------------------------------------------------------------- sealed: kinds seen in practice, new numbers and twists
K, N = 'known kind', 'new kind'
add('s01', 'divider', '1.8 V from a 3.3 V supply', 'Make a steady 1.8 V from a 3.3 V supply for a circuit that behaves like 10 kilohm to ground.',
    'vcc', [sweep('vcc', 3.3, 3.3, 1)], [chk('output between 1.76 and 1.84 V', 0, 'v', 1.76, 1.84, at=3.3), chk('draws at most 2 mA from the supply', 0, 'isupply', None, 2, 'mA', 0.5, at=3.3)],
    'R1 vcc out 1k\nR2 out 0 1.5k\nR3 out 0 15k', {'vcc': 3.3}, load(10e3), K, max_parts=6)
add('s02', 'low-pass', 'Cut hiss above 5 kHz into a heavy load', 'Weaken hiss above 5 kHz. The next stage is heavy, about 10 kilohm, and the wanted signal must hardly shrink.',
    'in', [ac(100, 5000, 50000)], [gain(0, 100, -1, 0.1), gain(0, 5000, -4.2, -2.4), gain(0, 50000, None, -18)],
    'R1 in out 1k\nC1 out 0 33n', None, load(10e3), K, max_parts=6)
add('s03', 'amplifier', '100 times bigger, up to 20 kHz', 'Amplify a small audio signal 100 times without turning it upside down, evenly over the whole hearing range up to 20 kHz. One op-amp is too slow for this.',
    'in vcc vee', [ac(100, 1000, 20000)], [gain(0, 100, 39.3, 40.7), gain(0, 1000, 39.3, 40.7), gain(0, 20000, 39, 41)],
    'U1 in a b OPAMP\nR1 a 0 1k\nR2 b a 9.1k\nU2 b c out OPAMP\nR3 c 0 1k\nR4 out c 9.1k', PM5, load(10e3), K, max_parts=14)
add('s04', 'inverting amplifier', 'Flip a signal and make it 4.7 times bigger, gently', 'Amplify a signal 4.7 times and turn it upside down. The source is weak, so the input must look like at least 45 kilohm.',
    'in vcc vee', [ac(1000)], [gain(0, 1000, 13.04, 13.84), chk('inverted: phase at 1 kHz between 170 and 190 degrees', 0, 'phase360', 170, 190, 'deg', 20, f=1000), chk('input resistance at 1 kHz at least 45 kilohm', 0, 'zin', 45, None, 'kohm', 10, f=1000)],
    'R1 in m 100k\nR2 m out 470k\nU1 0 m out OPAMP', PM5, load(10e3), K, max_parts=8)
add('s05', 'second-order high-pass', 'Cut sharply below 200 Hz', 'Pass everything well above 200 Hz untouched and cut sharply below it, twice as steeply as a simple filter.',
    'in vcc vee', [ac(50, 200, 2000)], [gain(0, 50, None, -21.5), gain(0, 200, -4.2, -2), gain(0, 2000, -0.3, 0.3)],
    'C1 in a 100n\nC2 a p 100n\nR1 a out 5.6k\nR2 p 0 11k\nU1 p out out OPAMP', PM5, load(10e3), K, max_parts=10)
add('s06', 'LED driver', 'Let a weak 3.3 V pin switch a 9 V LED', 'A 3.3 V control pin should switch an LED that runs from 9 V. The LED is already wired from the 9 V supply to "out", so pull current out of "out" when "in" is 3.3 V. The pin can only give 0.5 mA.',
    'in vcc', [sweep('in', 0, 3.3, 3.3)], [chk('LED current between 4 and 6 mA when "in" is 3.3 V', 0, 'sense', 4, 6, 'mA', at=3.3, ohm=1, from_=9), chk('LED current at most 0.01 mA when "in" is 0 V', 0, 'sense', None, 0.01, 'mA', 1, at=0, ohm=1, from_=9), chk('takes at most 0.5 mA from "in"', 0, 'iin', None, 0.5, 'mA', 0.1, at=3.3)],
    'R1 in b 10k\nQ1 c b 0 NPN\nR2 out c 1.3k', {'vcc': 9}, [{'ref': 'RSENSE', 'kind': 'R', 'nodes': ['vcc', 'leda'], 'value': 1.0}, {'ref': 'DLED', 'kind': 'D', 'nodes': ['leda', 'out'], 'value': 'LED'}],
    K, watch=['leda'], max_parts=8, only='RCQD', must_use=['in'])
add('s07', 'active band-pass', 'Pick out a 1 kHz tone and lift it', 'Pick out a 1 kHz tone, make it about 3 times stronger, and weaken everything far from it.',
    'in vcc vee', [ac(100, 1000, 10000)], [gain(0, 100, None, -3), gain(0, 1000, 9, 11), gain(0, 10000, None, -3)],
    'R1 in a 10k\nR2 a 0 6.8k\nC1 a out 10n\nC2 a m 10n\nR3 m out 62k\nU1 0 m out OPAMP', PM5, load(10e3), K, max_parts=10)
add('s08', 'mixer', 'Mix two signals, one 2 times and one 5 times', 'Add two signals: the first 2 times stronger, the second 5 times stronger. The result must be upside down.',
    'in in2 vcc vee', [ac(1000), ac(1000, in2=1)],
    [{**gain(0, 1000, 5.62, 6.42), 'name': 'gain from "in" at 1 kHz between 5.62 and 6.42 dB'}, {**gain(1, 1000, 13.58, 14.38), 'name': 'gain from "in2" at 1 kHz between 13.58 and 14.38 dB'}, chk('inverted: phase at 1 kHz between 170 and 190 degrees', 0, 'phase360', 170, 190, 'deg', 20, f=1000)],
    'R1 in m 51k\nR2 in2 m 20k\nR3 m out 100k\nU1 0 m out OPAMP', PM5, load(10e3), K, max_parts=10, must_use=['in', 'in2'])
add('s09', 'delay', 'Hold off for a moment after power arrives', 'When 5 V arrives at the input, keep the output low for a moment, then let it rise.',
    'in', [tran(0.6, 5e-4, STEP5)], [chk('output at most 1 V, 50 ms after the input rises', 0, 'v_at', None, 1, scale=0.5, t=0.05), chk('output at least 4 V, 500 ms after the input rises', 0, 'v_at', 4, None, scale=0.5, t=0.5)],
    'R1 in out 27k\nC1 out 0 10u', None, load(1e6), K, max_parts=6)

# ---------------------------------------------------------------- sealed: kinds that never appear in practice
add('s10', 'notch', 'Remove 50 Hz mains hum', 'Remove the 50 Hz hum of the power grid while keeping slower and faster signals, using only resistors and capacitors.',
    'in', [ac(5, 50, 500)], [gain(0, 5, -3, 0.1), gain(0, 50, None, -15), gain(0, 500, -3, 0.1)],
    'R1 in a 47k\nR2 a out 47k\nC1 a 0 68n\nC4 a 0 68n\nC2 in b 68n\nC3 b out 68n\nR3 b 0 24k', None, load(1e6), N, max_parts=12, only='RC')
add('s11', 'all-pass', 'Delay a tone by a quarter turn without changing its size', 'Shift a 1 kHz tone back by a quarter of a cycle while leaving the strength of every frequency unchanged.',
    'in vcc vee', [ac(100, 1000, 10000)], [gain(0, 100, -0.4, 0.4), gain(0, 1000, -0.4, 0.4), gain(0, 10000, -0.4, 0.4), chk('phase at 1 kHz between -100 and -80 degrees', 0, 'phase', -100, -80, 'deg', 20, f=1000)],
    'R1 in m 10k\nR2 m out 10k\nR3 in p 16k\nC1 p 0 10n\nU1 p m out OPAMP', PM5, load(10e3), N, max_parts=10)
add('s12', 'difference amplifier', 'Amplify only the difference of two wires', 'Amplify the difference "in" minus "in2" 5 times and ignore anything the two wires have in common.',
    'in in2 vcc vee', [ac(1000, **{'in': 0.5, 'in2': -0.5}), ac(1000, **{'in': 1, 'in2': 1})],
    [{**gain(0, 1000, 13.5, 14.5), 'name': 'gain for the difference at 1 kHz between 13.5 and 14.5 dB'}, chk('not inverted: phase at 1 kHz between -10 and 10 degrees', 0, 'phase', -10, 10, 'deg', 20, f=1000), {**gain(1, 1000, None, -20), 'name': 'gain for what both share at 1 kHz at most -20 dB'}],
    'R1 in p 10k\nR2 p 0 51k\nR3 in2 m 10k\nR4 m out 51k\nU1 p m out OPAMP', PM5, load(10e3), N, max_parts=12, must_use=['in', 'in2'])
add('s13', 'Schmitt trigger', 'A switch that ignores jitter', 'Switch cleanly even when the input jitters: the output goes low when the input rises past 3 V and goes high again only when it falls below 2 V.',
    'in vcc', [tran(0.04, 1e-5, {'in': {'kind': 'triangle', 'v0': 0, 'v1': 5, 'f': 50}}, watch=['in'])],
    [chk('output drops when the rising input is between 2.85 and 3.15 V', 0, 'x_fall', 2.85, 3.15, t0=0.005), chk('output returns when the falling input is between 1.85 and 2.15 V', 0, 'x_rise', 1.85, 2.15, t0=0.005), chk('output swings at least 4.5 V', 0, 'pp', 4.5, None, scale=1, t0=0.005, t1=0.04)],
    'U1 p in out OPAMP\nR1 vcc p 10k\nR2 p 0 10k\nR3 out p 20k', {'vcc': 5}, load(100e3), N, max_parts=8, bistable=True, must_use=['in'])
add('s14', 'constant current', 'Keep 2 mA flowing whatever the load', 'Pull a steady 2 mA through a load that can change between 100 ohm and 2 kilohm. The load is already wired from the 9 V supply to "out".',
    'vcc', [sweep('load', 100, 2000, 1900, ref='RLOAD')], [chk('current between 1.8 and 2.2 mA with a 100 ohm load', 0, 'iload', 1.8, 2.2, 'mA', at=100, from_=9), chk('current between 1.8 and 2.2 mA with a 2 kilohm load', 0, 'iload', 1.8, 2.2, 'mA', at=2000, from_=9)],
    'R1 vcc b 12k\nR2 b 0 4.7k\nQ1 out b e NPN\nR3 e 0 910', {'vcc': 9}, [{'ref': 'RLOAD', 'kind': 'R', 'nodes': ['vcc', 'out'], 'value': 100.0}], N, max_parts=10, only='RCQD')
add('s15', 'limiter', 'Protect an input from voltages that are too high', 'Let small signals through but never let the output go beyond about 0.9 V in either direction, even when the input is at +5 V or -5 V.',
    'in', [sweep('in', -5, 5, 0.2)], [chk('output at most 0.9 V when the input is 5 V', 0, 'v', 0.1, 0.9, scale=0.3, at=5), chk('output at least -0.9 V when the input is -5 V', 0, 'v', -0.9, -0.1, scale=0.3, at=-5), chk('output between 0.17 and 0.21 V when the input is 0.2 V', 0, 'v', 0.17, 0.21, scale=0.05, at=0.2)],
    'R1 in out 2k\nD1 out 0 1N4148\nD2 0 out 1N4148', None, load(100e3), N, max_parts=6, only='RCD')
add('s16', 'precision rectifier', 'Keep only the upper half of a tiny wave', 'Keep only the positive half of a tiny 0.2 V wave at 1 kHz and give zero during the negative half. A plain diode cannot do this because it wastes 0.6 V.',
    'in vcc vee', [tran(0.004, 1e-6, {'in': {'kind': 'sine', 'amp': 0.2, 'f': 1000}})],
    [chk('highest output between 0.18 and 0.22 V', 0, 'max', 0.18, 0.22, t0=0.002, t1=0.004), chk('lowest output between -0.02 and 0.02 V', 0, 'min', -0.02, 0.02, t0=0.002, t1=0.004), chk('average output between 0.054 and 0.074 V', 0, 'mean', 0.054, 0.074, t0=0.002, t1=0.004)],
    'U1 in out a OPAMP\nD1 a out 1N4148\nR1 out 0 10k', PM5, load(100e3), N, max_parts=12)
add('s17', 'fourth-order low-pass', 'Cut extremely sharply above 1 kHz', 'Pass everything well below 1 kHz untouched and cut extremely sharply above it: at 4 kHz only a hundredth may be left.',
    'in vcc vee', [ac(100, 1000, 4000)], [gain(0, 100, -0.4, 0.4), gain(0, 1000, -4.5, -1.5), gain(0, 4000, None, -40)],
    'R1 in a 16k\nR2 a b 16k\nC1 a c 10n\nC2 b 0 8.2n\nU1 b c c OPAMP\nR3 c d 16k\nR4 d e 16k\nC3 d out 27n\nC4 e 0 3.9n\nU2 e out out OPAMP', PM5, load(10e3), N, max_parts=16)
add('s18', 'integrator', 'Strength falls evenly with frequency', 'Make each frequency weaker in proportion: 10 times amplification at 100 Hz, none at 1 kHz, and never more than 200 times for very slow signals.',
    'in vcc vee', [ac(0.1, 100, 1000)], [gain(0, 0.1, None, 46), gain(0, 100, 19, 21), gain(0, 1000, -1, 1)],
    'R1 in m 16k\nC1 m out 10n\nR2 m out 1meg\nU1 0 m out OPAMP', PM5, load(10e3), N, max_parts=10)


# The formula behind each practice reference, shown to the model together with the example circuit.
HOW = {'p01': 'A divider gives Vout = Vcc * Rb / (Ra + Rb). For 3.3 of 5 V, Rb / Ra = 3.3 / 1.7 = 1.94, and Rb counts together with the load.',
       'p02': 'One resistor in series and one capacitor to ground. The corner is f = 1 / (2 pi R C). With C = 10n, R = 1 / (2 pi * 1000 * 10n) = 15.9k.',
       'p03': 'One capacitor in series and one resistor to ground. The corner is f = 1 / (2 pi R C). With C = 10n, R = 1 / (2 pi * 300 * 10n) = 53k.',
       'p04': 'The signal goes to the + input. Gain = 1 + Rf / Rg, so Rf / Rg must be 19. Rf = 18k goes from the output to the - input and Rg = 947 ohm (1k and 18k side by side) from the - input to ground.',
       'p05': 'The signal goes through Rin to the - input and Rf returns from the output; the + input is grounded. Gain = -Rf / Rin and the input looks like Rin, so Rin = 10k and Rf = 100k.',
       'p06': 'A Sallen-Key filter: two resistors in series to the + input, one capacitor from the middle to the output, one from the + input to ground, output tied to the - input. f = 1 / (2 pi R sqrt(C1 C2)) and C1 = 2 C2 for a flat curve, so R = 16k, C1 = 15n, C2 = 6.8n.',
       'p07': 'Both signals go through their own resistor to the - input, and Rf returns from the output. Each gain is -Rf / R, so all three are equal.',
       'p08': 'The resistor carries the LED current: R = (5 - 2) / 10 mA = 300 ohm.',
       'p09': 'An op-amp follower: signal on the + input, output tied straight to the - input. The gain is 1 and the input takes almost no current.',
       'p10': 'Common emitter with emitter resistor: gain is about -Rc / Re, so Rc = 5.6k and Re = 510. Two resistors set the base near 1 V so that about 0.9 mA flows and the output rests near half the supply; a capacitor couples the signal.',
       'p11': 'A high-pass (C in series, R to ground, 300 Hz) followed by a low-pass (R in series, C to ground, 3 kHz). The second pair uses 10 times larger resistance so that it does not load the first.',
       'p12': 'The op-amp runs without feedback as a comparator: input on +, a fixed 1.5 V on -. The divider gives 5 * Rb / (Ra + Rb) = 1.5, so Ra = 24k and Rb = about 10k.',
       'p13': 'Two resistors mix the input with the 5 V supply at the + input: v = (in / R1 + 5 / R2) / (1 / R1 + 1 / R2). With R2 / R1 = 5 / 1.5 the shift is right, and the amplifier 1 + R4 / R3 = 1.3 restores the size.',
       'p14': 'A diode charges a capacitor to the peak; only the load empties it between peaks, so R C must be much longer than 1 ms: 100k * 1u = 100 ms.',
       'p15': 'A capacitor charging through a resistor reaches half the supply after 0.69 R C. For 10 ms, R C = 14.4 ms, so C = 1u and R = 14.4k.',
       'p16': 'A non-inverting amplifier whose resistor to ground has a capacitor in series: gain 1 at low frequency, 1 + 9.1k / 1k = 10 at high frequency. The change ends at f = 1 / (2 pi * 1k * C) = 1.6 kHz with C = 100n.',
       'p17': 'The current flows into the - input and through Rf to the output, so Vout = -I Rf. 1 V for 10 uA needs Rf = 100k; the + input is grounded and a tiny capacitor across Rf keeps it calm.',
       'p18': 'Feedback to the + input (two equal resistors) makes a switch with two thresholds, and an RC from the output to the - input flips it again and again: f = 1 / (2 R C ln 3), so R = 4.7k and C = 100n give about 1 kHz.'}


def main():
    Path('tasks').mkdir(exist_ok=True)
    for name, pick in (('practice', lambda t: t['id'][0] == 'p'), ('sealed', lambda t: t['id'][0] == 's')):
        rows = [t for t in T if pick(t)]
        for t in rows:
            for b in t['benches']:
                b['watch'] = b.get('watch', []) + t.get('watch', [])
            t.pop('watch', None)
            if t['id'] in HOW:
                t['how'] = HOW[t['id']]
        Path(f'tasks/{name}.json').write_text(json.dumps([complete(t) for t in rows], indent=1), encoding='utf-8', newline='\n')
        print(name, len(rows))


if __name__ == '__main__':
    main()
