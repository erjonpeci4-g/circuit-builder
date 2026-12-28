"""Turns a passing circuit into a circuit board. Runs inside the KiCad container (see board.sh).

python3 -m cb.board <jobs.json> <out folder>       jobs: [{"name", "title", "netlist", "ports"}]

Supported: up to 16 surface-mount parts plus supply capacitors, two layers, ground poured on both sides, one pin
header. Placement is simulated annealing on a grid; the router is my own A* with rip-up. KiCad is the judge: its design
rule check must report no errors and no unconnected points, and the netlist read back from the board must equal the one
that was simulated. If a try fails, the next seed is tried.
"""
import heapq
import json
import math
import random
import subprocess
import sys
from pathlib import Path

import pcbnew

from .parts import parse, show

LIB = '/usr/share/kicad/footprints/'
G = 0.25                          # routing grid, mm
TRACK, GAP, VIA, HOLE = 0.25, 0.2, 0.6, 0.3
SLOT = (5.5, 5.0)
FOOT = {'R': 'Resistor_SMD:R_0805_2012Metric', 'C': 'Capacitor_SMD:C_0805_2012Metric', 'Cbig': 'Capacitor_SMD:C_1206_3216Metric',
        'D': 'Diode_SMD:D_SOD-123', 'LED': 'LED_SMD:LED_0805_2012Metric', 'Q': 'Package_TO_SOT_SMD:SOT-23', 'U': 'Package_TO_SOT_SMD:SOT-23-5'}
REAL = {'1N4148': '1N4148W', 'LED': 'red LED', 'NPN': 'MMBT3904', 'PNP': 'MMBT3906', 'OPAMP': 'TLV9101'}
MM = pcbnew.FromMM


def pins(p, vee):
    """Which net each numbered pad belongs to, from the makers' pinouts."""
    if p.kind == 'D':
        return {'1': p.nodes[1], '2': p.nodes[0]}  # pad 1 is the cathode
    if p.kind == 'Q':
        return {'1': p.nodes[1], '2': p.nodes[2], '3': p.nodes[0]}  # SOT-23: base, emitter, collector
    if p.kind == 'U':
        return {'1': p.nodes[2], '2': vee, '3': p.nodes[0], '4': p.nodes[1], '5': 'vcc'}  # SOT-23-5: OUT V- IN+ IN- V+
    return {'1': p.nodes[0], '2': p.nodes[1]}


def items(job):
    """Every part on the board: (ref, footprint, value, {pad: net}). Op-amps get a 100 nF supply capacitor each."""
    parts, ports = parse(job['netlist']), job['ports']
    vee = 'vee' if 'vee' in ports else '0'
    out = []
    for p in parts:
        foot = 'LED' if p.value == 'LED' else 'Cbig' if p.kind == 'C' and p.value > 9e-6 else p.kind
        out.append((p.ref, foot, show(p.value).replace('meg', 'M') if p.kind in 'RC' else REAL[p.value], pins(p, vee)))
    for i, p in enumerate([p for p in parts if p.kind == 'U']):
        out.append((f'CS{2 * i + 1}', 'C', '100n', {'1': 'vcc', '2': '0'}))
        if vee == 'vee':
            out.append((f'CS{2 * i + 2}', 'C', '100n', {'1': '0', '2': 'vee'}))
    order = [n for n in ('vcc', '0', 'vee', 'in', 'in2', 'out') if n == '0' or n == 'out' or n in ports]
    head = ('J1', f'Connector_PinHeader_2.54mm:PinHeader_1x{len(order):02d}_P2.54mm_Vertical', 'pins', {str(i + 1): n for i, n in enumerate(order)})
    return head, out, order


def load(name):
    lib, foot = name.split(':')
    return pcbnew.FootprintLoad(LIB + lib + '.pretty', foot)


def place(head, parts, rng):
    """Simulated annealing: which slot and which rotation gives the shortest total wiring."""
    n = len(parts)
    cols = max(2, math.ceil(math.sqrt(n * 1.1)))
    rows = max(math.ceil(n / cols), math.ceil(len(head[3]) * 2.54 / SLOT[1]))
    shape = {}
    for ref, foot, _, nets in [head, *parts]:
        fp = load(FOOT.get(foot, foot))
        shape[ref] = {p.GetNumber(): (p.GetPosition().x / 1e6, p.GetPosition().y / 1e6) for p in fp.Pads()}
    x0, y0 = 8.0, 3.5
    height = max(rows * SLOT[1], len(head[3]) * 2.54) + 3
    slots = [(x0 + (c + 0.5) * SLOT[0], y0 + (r + 0.5) * SLOT[1] - 2.5 + 1) for r in range(rows) for c in range(cols)]
    where = list(range(len(slots)))
    rng.shuffle(where)
    turn = {p[0]: rng.randrange(4) for p in parts}
    hy = (height - (len(head[3]) - 1) * 2.54) / 2

    def pad(ref, num, slot):
        x, y = shape[ref][num]
        for _ in range(turn[ref]):
            x, y = y, -x
        return slot[0] + x, slot[1] + y

    def length():
        net = {}
        for num, name in head[3].items():
            net.setdefault(name, []).append((3.0, hy + shape['J1'][num][1]))
        for i, (ref, _, _, nets) in enumerate(parts):
            for num, name in nets.items():
                net.setdefault(name, []).append(pad(ref, num, slots[where[i]]))
        total = 0
        for name, pts in net.items():
            if name != '0':  # ground is a copper area, it needs no wiring
                xs, ys = zip(*pts)
                total += (max(xs) - min(xs) + max(ys) - min(ys)) * (0.6 if name in ('vcc', 'vee') else 1)
        return total

    now, t, steps = length(), 12.0, 5000
    for k in range(steps):
        t = 12.0 * (0.05 / 12.0) ** (k / steps)
        if rng.random() < 0.6:
            a, b = rng.randrange(n), rng.randrange(len(where))
            where[a], where[b] = where[b], where[a]
            undo = ('swap', a, b)
        else:
            ref = parts[rng.randrange(n)][0]
            undo = ('turn', ref, turn[ref])
            turn[ref] = rng.randrange(4)
        new = length()
        if new <= now or rng.random() < math.exp((now - new) / t):
            now = new
        elif undo[0] == 'swap':
            where[undo[1]], where[undo[2]] = where[undo[2]], where[undo[1]]
        else:
            turn[undo[1]] = undo[2]
    spot = {'J1': ((3.0, hy), 0), **{p[0]: (slots[where[i]], turn[p[0]]) for i, p in enumerate(parts)}}
    return spot, (x0 + cols * SLOT[0] + 1.0, height)


class Router:
    """Two-layer A* on a grid. A net may push through another net's track at a high price; that net is then redone."""

    def __init__(self, size, pads):
        self.nx, self.ny = int(size[0] / G), int(size[1] / G)
        self.size, self.pads = size, pads
        self.static = [{}, {}], {}      # per layer {cell: nets of pads too close for a track}, and for vias
        for net, (x0, y0, x1, y1), layers, _ in pads:
            for cx in range(int((x0 - 1) / G), int((x1 + 1) / G) + 2):
                for cy in range(int((y0 - 1) / G), int((y1 + 1) / G) + 2):
                    d = math.hypot(max(x0 - cx * G, 0, cx * G - x1), max(y0 - cy * G, 0, cy * G - y1))
                    if d < TRACK / 2 + GAP + 0.01:
                        for l in layers:
                            self.static[0][l].setdefault((cx, cy), set()).add(net)
                    if d < VIA / 2 + GAP + 0.01:
                        self.static[1].setdefault((cx, cy), set()).add(net if d >= VIA / 2 + 0.05 else '*')
        self.used = {}                  # route id -> (net, track cells, via cells)
        self.track = [{}, {}]           # cells no other net's track may use, counted per route
        self.via = {}

    def _mark(self, rid, add):
        net, cells, vias = self.used[rid]

        def put(table, c, r):
            for dx in range(-3, 4):
                for dy in range(-3, 4):
                    if dx * dx + dy * dy < r * r:
                        s = table.setdefault((c[0] + dx, c[1] + dy), {})
                        if add:
                            s[rid] = net
                        else:
                            s.pop(rid, None)
        for l, x, y in cells:
            put(self.track[l], (x, y), 1.9)
            put(self.via, (x, y), 2.6)
        for c in vias:
            for l in (0, 1):
                put(self.track[l], c, 2.6)
            put(self.via, c, 3.3)

    def price(self, net, l, c, via=False):
        """None if a pad is in the way, else (extra cost, ids of the routes in the way)."""
        x, y = c[0] * G, c[1] * G
        edge = 0.7 if not via else 0.9
        if not (edge <= x <= self.size[0] - edge and edge <= y <= self.size[1] - edge):
            return None
        near = self.static[1].get(c, ()) if via else self.static[0][l].get(c, ())
        if any(n != net for n in near):
            return None
        hit = [r for r, n in (self.via if via else self.track[l]).get(c, {}).items() if n != net]
        return 25 * len(hit), hit

    def route(self, rid, net, start, goals, ground):
        """start: set of (layer, x, y). goals: same, or for ground any place where a via fits."""
        def rest(x, y):
            return 0 if ground else min(max(abs(x - a), abs(y - b)) for _, a, b in near)
        near = list(goals)[:60] if goals else []
        heap, came, cost = [], {}, {}
        for s in start:
            if self.price(net, s[0], s[1:]) is not None:
                cost[s] = 0
                heapq.heappush(heap, (rest(*s[1:]), 0, s))
        end = None
        while heap:
            _, g, s = heapq.heappop(heap)
            if g > cost[s]:
                continue
            l, x, y = s
            if s in goals or (ground and s not in start and s in came and came[s][0] != l):
                end = s
                break
            for dx, dy, dc in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.42), (1, -1, 1.42), (-1, 1, 1.42), (-1, -1, 1.42)):
                n = (l, x + dx, y + dy)
                p = self.price(net, l, n[1:])
                c = g + dc + p[0] + (0.3 if l else 0) if p else 1e9
                if c < cost.get(n, 1e9):
                    cost[n] = c
                    came[n] = s
                    heapq.heappush(heap, (c + rest(*n[1:]), c, n))
            n = (1 - l, x, y)
            p, q = self.price(net, 0, (x, y), True), self.price(net, 1 - l, (x, y))
            if p and q and g + 12 + p[0] < cost.get(n, 1e9):
                cost[n] = c = g + 12 + p[0]
                came[n] = s
                heapq.heappush(heap, (c + rest(x, y), c, n))
        if end is None:
            return None
        path = [end]
        while path[-1] in came:
            path.append(came[path[-1]])
        vias = {b[1:] for a, b in zip(path, path[1:]) if a[0] != b[0]}
        hit = set()
        for s in path:
            hit |= set(self.price(net, s[0], s[1:])[1])
        for v in vias:
            hit |= set(self.price(net, 0, v, True)[1])
        return path, vias, hit

    def solve(self, rng):
        """Joins the pads of every net. Returns {route: (net, path, vias)} or None."""
        nets = {}
        for i, (net, _, _, _) in enumerate(self.pads):
            nets.setdefault(net, []).append(i)
        todo = []
        for net, ids in nets.items():
            if net == '0':
                todo += [(net, i, None) for i in ids if len(self.pads[i][2]) == 1]
            else:  # shortest tree over the pads
                inside, left = [ids[0]], ids[1:]
                while left:
                    a, b = min(((a, b) for a in inside for b in left), key=lambda ab: math.dist(self.pads[ab[0]][3], self.pads[ab[1]][3]))
                    todo.append((net, a, b))
                    inside.append(b)
                    left.remove(b)
        todo.sort(key=lambda t: (t[0] == '0', 0 if t[2] is None else math.dist(self.pads[t[1]][3], self.pads[t[2]][3])))
        jobs, done, tries = dict(enumerate(todo)), {}, 0

        def cells(i):
            net, (x0, y0, x1, y1), layers, c = self.pads[i]
            got = {(l, x, y) for l in layers for x in range(math.ceil((x0 + .1) / G), int((x1 - .1) / G) + 1) for y in range(math.ceil((y0 + .1) / G), int((y1 - .1) / G) + 1)}
            if len(layers) == 2:  # round pins: the corners of the box are not copper
                got = {s for s in got if math.hypot(s[1] * G - c[0], s[2] * G - c[1]) < 0.7}
            return got or {(l, round(c[0] / G), round(c[1] / G)) for l in layers}

        queue = list(jobs)
        while queue:
            tries += 1
            if tries > 12 * len(jobs):
                return None
            rid = queue.pop(0)
            net, a, b = jobs[rid]
            r = self.route(rid, net, cells(a), cells(b) if b is not None else set(), b is None)
            if r is None:
                return None
            path, vias, hit = r
            for h in hit:
                self._mark(h, False)
                del self.used[h], done[h]
                queue.append(h)
            self.used[rid] = (net, set(path), vias)
            self._mark(rid, True)
            done[rid] = (net, path, vias, a, b)
        return done


def build(job, folder, seed):
    rng = random.Random(seed)
    head, parts, order = items(job)
    spot, size = place(head, parts, rng)
    board = pcbnew.NewBoard(str(folder / f'{job["name"]}.kicad_pcb'))
    names = sorted({n for p in [head, *parts] for n in p[3].values()})
    nets = {}
    for n in names:
        nets[n] = pcbnew.NETINFO_ITEM(board, 'GND' if n == '0' else n.upper() if n in order else n)
        board.Add(nets[n])
    rules = board.GetDesignSettings()
    rules.m_TrackMinWidth, rules.m_MinClearance, rules.m_ViasMinSize, rules.m_MinThroughDrill = MM(0.15), MM(0.15), MM(0.5), MM(0.3)
    pads = []
    for ref, foot, value, wiring in [head, *parts]:
        fp = load(FOOT.get(foot, foot))
        (x, y), turn = spot[ref]
        board.Add(fp)
        fp.SetReference(ref)
        fp.SetValue(value)
        fp.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
        fp.SetOrientationDegrees(90 * turn)
        fp.Value().SetVisible(False)
        for pad in fp.Pads():
            net = wiring.get(pad.GetNumber())
            if net is None:
                continue
            pad.SetNet(nets[net])
            b = pad.GetBoundingBox()
            box = (b.GetLeft() / 1e6, b.GetTop() / 1e6, b.GetRight() / 1e6, b.GetBottom() / 1e6)
            pads.append((net, box, (0, 1) if ref == 'J1' else (0,), (pad.GetPosition().x / 1e6, pad.GetPosition().y / 1e6)))
    for i, n in enumerate(order):
        label(board, 'GND' if n == '0' else n.upper(), 5.0, spot['J1'][0][1] + 2.54 * i, 0.8, left=True)
    names_on_board(board, size)
    edge = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_RECT)
    edge.SetStart(pcbnew.VECTOR2I(0, 0))
    edge.SetEnd(pcbnew.VECTOR2I(MM(size[0]), MM(size[1])))
    edge.SetLayer(pcbnew.Edge_Cuts)
    edge.SetWidth(MM(0.1))
    board.Add(edge)
    done = Router(size, pads).solve(rng)
    if done is None:
        return None
    layer = (pcbnew.F_Cu, pcbnew.B_Cu)

    def track(net, l, a, b):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pcbnew.VECTOR2I(MM(a[0]), MM(a[1])))
        t.SetEnd(pcbnew.VECTOR2I(MM(b[0]), MM(b[1])))
        t.SetWidth(MM(TRACK))
        t.SetLayer(layer[l])
        t.SetNet(nets[net])
        board.Add(t)

    for net, path, vias, a, b in done.values():
        run = [path[0]]
        for p, q in zip(path, path[1:]):
            if p[0] != q[0]:
                if len(run) > 1:
                    track(net, p[0], [v * G for v in run[0][1:]], [v * G for v in p[1:]])
                run = [q]
            elif len(run) > 1 and (q[1] - p[1], q[2] - p[2]) != (p[1] - run[-2][1], p[2] - run[-2][2]):
                track(net, p[0], [v * G for v in run[0][1:]], [v * G for v in p[1:]])
                run = [p, q]
            else:
                run.append(q)
        if len(run) > 1:
            track(net, run[0][0], [v * G for v in run[0][1:]], [v * G for v in run[-1][1:]])
        for x, y in vias:
            v = pcbnew.PCB_VIA(board)
            v.SetPosition(pcbnew.VECTOR2I(MM(x * G), MM(y * G)))
            v.SetWidth(MM(VIA))
            v.SetDrill(MM(HOLE))
            v.SetNet(nets[net])
            board.Add(v)
    for l in layer:
        z = pcbnew.ZONE(board)
        z.SetLayer(l)
        z.SetNet(nets['0'])
        o = z.Outline()
        o.NewOutline()
        for x, y in ((0.5, 0.5), (size[0] - 0.5, 0.5), (size[0] - 0.5, size[1] - 0.5), (0.5, size[1] - 0.5)):
            o.Append(MM(x), MM(y))
        z.SetLocalClearance(MM(0.25))
        z.SetMinThickness(MM(0.25))
        z.SetThermalReliefGap(MM(0.25))
        z.SetThermalReliefSpokeWidth(MM(0.3))
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
        board.Add(z)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    path = folder / f'{job["name"]}.kicad_pcb'
    pcbnew.SaveBoard(str(path), board)
    # black board with gold-plated pads
    text = path.read_text(encoding='utf-8')
    mask = ''.join(f'(layer "{l}.Mask" (type "{t} Solder Mask") (color "Black") (thickness 0.01))' for l, t in (('F', 'Top'), ('B', 'Bottom')))
    copper = '(layer "F.Cu" (type "copper") (thickness 0.035))(layer "dielectric 1" (type "core") (thickness 1.51) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))(layer "B.Cu" (type "copper") (thickness 0.035))'
    first, last = mask.split(')(layer "B.Mask"')[0] + ')', '(layer "B.Mask"' + mask.split('(layer "B.Mask"')[1]
    path.write_text(text.replace('(setup', f'(setup (stackup {first}{copper}{last}(copper_finish "ENIG"))', 1), encoding='utf-8')
    return {'file': path, 'size': size, 'parts': [(r, v, {k: n for k, n in w.items()}) for r, _, v, w in parts], 'head': head[3],
            'length': sum(math.dist(a[1:], b[1:]) * G for _, p, *_ in done.values() for a, b in zip(p, p[1:])), 'vias': sum(len(d[2]) for d in done.values())}


def names_on_board(board, size):
    """Prints each part's name beside it, at the side where it covers the least of its neighbours."""
    def box(b):
        return b.GetLeft() / 1e6, b.GetTop() / 1e6, b.GetRight() / 1e6, b.GetBottom() / 1e6
    solid, taken = {}, []
    for f in board.GetFootprints():
        solid[f.GetReference()] = box(f.GetBoundingBox(False))
    for d in board.GetDrawings():
        taken.append(box(d.GetBoundingBox()))
    for f in board.GetFootprints():
        ref, t = f.GetReference(), f.Reference()
        t.SetVisible(ref != 'J1')
        if ref == 'J1':
            continue
        t.SetTextSize(pcbnew.VECTOR2I(MM(0.8), MM(0.8)))
        t.SetTextThickness(MM(0.12))
        t.SetTextAngleDegrees(0)
        x0, y0, x1, y1 = solid[ref]
        w, h = 0.75 * len(ref) + 0.1, 1.35  # with a little air
        cx, cy, best = (x0 + x1) / 2, (y0 + y1) / 2, None
        for k, (x, y) in enumerate(((cx, y0 - h / 2), (cx, y1 + h / 2), (x1 + w / 2, cy), (x0 - w / 2, cy), (x0 + w / 2, y0 - h / 2), (x1 - w / 2, y0 - h / 2), (x0 + w / 2, y1 + h / 2), (x1 - w / 2, y1 + h / 2))):
            me = (x - w / 2, y - h / 2, x + w / 2, y + h / 2)
            over = sum(max(0, min(me[2], o[2]) - max(me[0], o[0])) * max(0, min(me[3], o[3]) - max(me[1], o[1])) for o in [*(b for r, b in solid.items() if r != ref), *taken])
            out = me[0] < 0.4 or me[1] < 0.4 or me[2] > size[0] - 0.4 or me[3] > size[1] - 0.4
            score = over + 100 * out + 0.01 * k
            if best is None or score < best[0]:
                best = score, x, y, me
        t.SetPosition(pcbnew.VECTOR2I(MM(best[1]), MM(best[2])))
        taken.append(best[3])


def label(board, text, x, y, h, left=False):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(pcbnew.VECTOR2I(MM(x), MM(y)))
    t.SetTextSize(pcbnew.VECTOR2I(MM(h), MM(h)))
    t.SetTextThickness(MM(h * 0.15))
    t.SetLayer(pcbnew.F_SilkS)
    if left:
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_LEFT)
    board.Add(t)


def cli(*args):
    return subprocess.run(['kicad-cli', *map(str, args)], capture_output=True, text=True)


def same_circuit(b, folder, name):
    """Reads the wiring back from the finished board file and compares it with the simulated circuit, pin by pin."""
    board = pcbnew.LoadBoard(str(b['file']))
    got = {(f.GetReference(), p.GetNumber()): p.GetNetname() for f in board.GetFootprints() for p in f.Pads()}
    want = {('J1', k): n for k, n in b['head'].items()} | {(r, k): n for r, _, w in b['parts'] for k, n in w.items()}
    plain = {k: ('0' if v == 'GND' else v.lower()) for k, v in got.items()}
    return plain == {k: v.lower() for k, v in want.items()}


def make(job, out):
    folder = out / job['name']
    folder.mkdir(parents=True, exist_ok=True)
    why = ''
    for seed in range(24):
        b = build(job, folder, seed)
        if b is None:
            why = 'no route found'
            print('  ', job['name'], seed, why, flush=True)
            continue
        cli('pcb', 'drc', '--format', 'json', '--severity-all', '-o', folder / 'drc.json', b['file'])
        drc = json.loads((folder / 'drc.json').read_text())
        bad = [v for v in drc['violations'] if v['severity'] == 'error']
        if bad or drc['unconnected_items']:
            why = f'{len(bad)} rule errors ({bad[0]["type"] if bad else ""}), {len(drc["unconnected_items"])} unconnected'
            print('  ', job['name'], seed, why, flush=True)
            continue
        if not same_circuit(b, folder, job['name']):
            why = 'the board is not the simulated circuit'
            continue
        made = folder / 'manufacturing'
        made.mkdir(exist_ok=True)
        cli('pcb', 'export', 'gerbers', '--layers', 'F.Cu,B.Cu,F.Mask,B.Mask,F.Paste,F.SilkS,Edge.Cuts', '-o', f'{made}/', b['file'])
        cli('pcb', 'export', 'drill', '-o', f'{made}/', b['file'])
        cli('pcb', 'export', 'pos', '--format', 'csv', '--units', 'mm', '-o', made / 'positions.csv', b['file'])
        for side, layers in (('front', 'F.Cu,F.Mask,F.SilkS,Edge.Cuts'), ('back', 'B.Cu,Edge.Cuts')):
            cli('pcb', 'export', 'svg', '--mode-single', '--page-size-mode', '2', '--exclude-drawing-sheet', '--layers', layers, '-o', folder / f'{side}.svg', b['file'])
        cli('pcb', 'render', '--side', 'top', '--background', 'transparent', '--quality', 'basic', '--use-board-stackup-colors', '-w', '1200', '-h', '825', '--light-top', '0.6', '--light-side', '0.45', '--light-camera', '0.3', '--zoom', '0.9', '--rotate', '-32,0,18', '-o', folder / 'board.png', b['file'])
        r = {'name': job['name'], 'ok': True, 'seed': seed, 'errors': 0, 'unconnected': 0, 'warnings': len(drc['violations']), 'warning_kinds': sorted({v['type'] for v in drc['violations']}),
             'width_mm': round(b['size'][0], 1), 'height_mm': round(b['size'][1], 1), 'parts': [(x, v) for x, v, _ in b['parts']], 'track_mm': round(b['length'], 1), 'vias': b['vias'],
             'files': sorted(p.name for p in made.iterdir())}
        break
    else:
        r = {'name': job['name'], 'ok': False, 'why': why}
    (folder / 'board.json').write_text(json.dumps(r, indent=1))
    return r


if __name__ == '__main__':
    out = Path(sys.argv[2])
    for job in json.loads(Path(sys.argv[1]).read_text()):
        r = make(job, out)
        print(json.dumps({k: r.get(k) for k in ('name', 'ok', 'why', 'seed', 'warnings', 'warning_kinds', 'width_mm', 'height_mm', 'vias')}), flush=True)
