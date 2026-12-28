"""Writes the simulator files. The circuit is the same in both; only the grammar differs.

The op-amp is my own small behavioural model with the headline numbers of the TI TLV9101 datasheet (SBOS943):
gain-bandwidth 1.1 MHz, slew rate 4.5 V/us, output that stops at the supply rails. Transistor, diode and LED
parameters are simplified sets I chose to sit inside the usual 2N3904/2N3906, 1N4148 and red LED ranges.
"""
import math

GBW, SLEW, AOL, CC, ROUT, VOS = 1.1e6, 4.5e6, 1e6, 100e-12, 100.0, 0.3e-3
GM = 2 * math.pi * GBW * CC
IMAX = SLEW * CC
BJT = 'IS=6.7e-15 BF={bf:g} VAF=74 IKF=0.07 ISE=6.7e-15 NE=1.5 BR=0.7 RB=10 RC=1 CJE=4.5e-12 CJC=3.6e-12 TF=3e-10 TR=2.4e-7'
DIODE = {'1N4148': 'IS={i:g} N=1.75 RS=0.57 CJO=4e-12 TT=5e-9', 'LED': 'IS={i:g} N=1.8 RS=2 CJO=2e-11'}
DIODE_IS = {'1N4148': 2.5e-9, 'LED': 1e-20}
BF = 200.0


def num(x):
    return f'{x:.10g}'


def circuit(parts, task, xyce, vary=None):
    """Element lines for the design plus the fixed surroundings given by the request. vary: {(ref, what): value}."""
    vary = vary or {}
    out, models = [], []
    vee = 'vee' if 'vee' in task['ports'] else '0'
    given = [(g['ref'], g['kind'], g['nodes'], g['value']) for g in task.get('given', [])]
    for ref, kind, nodes, value in [(p.ref, p.kind, p.nodes, p.value) for p in parts] + given:
        r, n = ref.lower(), nodes
        if kind == 'R':
            out.append(f'R_{r} {n[0]} {n[1]} {num(vary.get((ref, "v"), value))}')
        elif kind == 'C':
            out.append(f'C_{r} {n[0]} {n[1]} {num(vary.get((ref, "v"), value))}')
        elif kind == 'D':
            out.append(f'D_{r} {n[0]} {n[1]} MD_{r}')
            models.append(f'.model MD_{r} D({DIODE[value].format(i=vary.get((ref, "is"), DIODE_IS[value]))})')
        elif kind == 'Q':
            out.append(f'Q_{r} {n[0]} {n[1]} {n[2]} MQ_{r}')
            models.append(f'.model MQ_{r} {value}({BJT.format(bf=vary.get((ref, "bf"), BF))})')
        elif kind == 'U':
            p, m, o = n
            drive = f'{IMAX:g}*tanh({GM / IMAX:.10g}*(v(ps_{r})-v({m})))'
            out += [f'V_{r}_os ps_{r} {p} {num(vary.get((ref, "vos"), VOS))}',
                    f'B_{r} 0 g_{r} I=' + ('{' + drive + '}' if xyce else drive),
                    f'R_{r}_g g_{r} 0 {num(AOL / GM)}',
                    f'C_{r}_g g_{r} 0 {num(vary.get((ref, "cc"), CC))}',
                    f'D_{r}_h g_{r} vcc MCLAMP', f'D_{r}_l {vee} g_{r} MCLAMP',
                    f'E_{r} x_{r} 0 g_{r} 0 1', f'R_{r}_o x_{r} {o} {num(ROUT)}', f'I_{r}_q vcc {vee} 1.15e-4']
            if not any(x.startswith('.model MCLAMP') for x in models):
                models.append('.model MCLAMP D(IS=1e-14 N=0.05)')
    return out + models


def wave(w):
    if w['kind'] == 'sine':
        return f'SIN({num(w.get("dc", 0))} {num(w["amp"])} {num(w["f"])})'
    if w['kind'] == 'step':
        return f'PULSE({num(w["v0"])} {num(w["v1"])} {num(w["t0"])} {num(w["rise"])} {num(w["rise"])} 1e3 2e3)'
    if w['kind'] == 'triangle':
        t = 0.5 / w['f']
        return f'PULSE({num(w["v0"])} {num(w["v1"])} 0 {num(t)} {num(t)} {num(t * 1e-6)} {num(2 * t)})'
    raise ValueError(w['kind'])


def sources(task, bench):
    out, waves, ac = [], bench.get('wave', {}), bench.get('ac', {'in': 1})
    dc = {**task.get('dc', {}), **bench.get('dc_set', {})}
    for port in task['ports']:
        kind = 'I' if port in task.get('current_ports', []) else 'V'
        a, b = ('0', port) if kind == 'I' else (port, '0')
        level = task['supply'][port] if port in ('vcc', 'vee') else dc.get(port, 0.0)
        line = f'{kind}S_{port} {a} {b} DC {num(level)}'
        if bench['kind'] == 'ac' and port in ac:
            line += f' AC {num(abs(ac[port]))}' + (' 180' if ac[port] < 0 else '')
        if bench['kind'] == 'tran' and port in waves:
            line += ' ' + wave(waves[port])
        out.append(line)
    return out


def watched(task, bench):
    """Signals to save, as (name, kind) with kind v or i."""
    sig = [('out', 'v')]
    if bench['kind'] == 'ac' and 'in' in task['ports'] and 'in' not in task.get('current_ports', []):
        sig.append(('VS_in', 'i'))
    if bench['kind'] == 'dc':
        sig += [(f'VS_{p}', 'i') for p in ('vcc', 'in') if p in task['ports'] and p not in task.get('current_ports', [])]
    return sig + [(n, 'v') for n in bench.get('watch', [])]


def changes(parts, vary):
    """ngspice commands that change part values in place, so one process can try many designs."""
    cmd = []
    for (ref, what), v in vary.items():
        r = ref.lower()
        kind = next(p.kind for p in parts if p.ref == ref)
        cmd.append({'v': f'alter {kind.lower()}_{r} = {num(v)}', 'cc': f'alter c_{r}_g = {num(v)}',
                    'vos': f'alter v_{r}_os = {num(v)}', 'bf': f'altermod mq_{r} bf = {num(v)}',
                    'is': f'altermod md_{r} is = {num(v)}'}[what])
    return cmd


def ngspice(parts, task, bench, samples):
    """One file that runs the bench once per sample. Results go to s<sample>_<n>.raw."""
    sig = ' '.join(f'v({n})' if k == 'v' else f'i({n})' for n, k in watched(task, bench))
    lines = ['* Circuit Builder', *circuit(parts, task, False), *sources(task, bench), '.options noacct reltol=1e-5 trtol=1', '.control', 'set filetype=binary']
    k = bench['kind']
    if k == 'ac':
        runs = [f'ac lin 1 {num(f)} {num(f)}' for f in bench['f']] if 'f' in bench else [f'ac dec {bench["dec"]} {num(bench["f0"])} {num(bench["f1"])}']
    elif k == 'dc':
        s = bench['sweep']
        name = ('is_' if s['port'] in task.get('current_ports', []) else 'vs_') + s['port']
        runs = [f'dc {name} {num(s["from"])} {num(s["to"])} {num(s["step"])}'] if s['port'] != 'load' else \
               [f'dc r_{s["ref"].lower()} {num(s["from"])} {num(s["to"])} {num(s["step"])}']
    else:
        runs = [f'tran {num(bench["step"])} {num(bench["stop"])} 0 {num(bench["step"])}' + (' uic' if bench.get('uic') else '')]
    for i, vary in enumerate(samples):
        lines += changes(parts, vary)
        for j, r in enumerate(runs):
            lines += [r, f'write s{i}_{j}.raw {sig}', 'destroy all']
    return '\n'.join(lines + ['quit', '.endc', '.end', ''])


def xyce(parts, task, bench, vary=None):
    """One Xyce file for one sample; results go to out.csv."""
    k = bench['kind']
    sig = []
    for n, kind in watched(task, bench):
        f = 'V' if kind == 'v' else 'I'
        sig += [f'{f}R({n})', f'{f}I({n})'] if k == 'ac' else [f'{f}({n})']
    lines = ['* Circuit Builder', *circuit(parts, task, True, vary), *sources(task, bench)]
    if k == 'ac':
        if 'f' in bench:
            lines += ['.AC DATA=spots', '.DATA spots', '+ freq', *[f'+ {num(f)}' for f in bench['f']], '.ENDDATA']
        else:
            lines.append(f'.AC DEC {bench["dec"]} {num(bench["f0"])} {num(bench["f1"])}')
    elif k == 'dc':
        s = bench['sweep']
        name = f'R_{s["ref"].lower()}' if s['port'] == 'load' else ('IS_' if s['port'] in task.get('current_ports', []) else 'VS_') + s['port']
        lines.append(f'.DC {name} {num(s["from"])} {num(s["to"])} {num(s["step"])}')
    else:
        lines.append(f'.TRAN {num(bench["step"])} {num(bench["stop"])} 0 {num(bench["step"])}' + (' UIC' if bench.get('uic') else ''))
    x = {'ac': 'AC', 'dc': 'DC', 'tran': 'TRAN'}[k]
    return '\n'.join(lines + [f'.PRINT {x} FORMAT=CSV PRECISION=12 FILE=out.csv ' + ' '.join(sig), '.END', ''])
