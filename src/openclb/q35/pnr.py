"""Place & route for the PIC18-Q35 CLB: Yosys JSON netlist (LUT1-4 / DFF / IB / OB) -> FASM.

Port of clb-re/frontend/pnr.js; for the same netlist and seed it makes the same random draws and the same decisions,
so the FASM is identical.

  pack    : LUTs + DFFs -> BLEs (one LUT4 + FF each, single output)
  place   : simulated annealing on the 8x16 grid (columns and rows wrap)
  route   : PathFinder negotiated congestion over the CLB mux graph, with LUT pin permutation
  emit    : FASM feature lines, consumed by assemble.py

Speed-ups that do not change results: the annealing cost is updated incrementally (the cost is an integer function
of the placement, so the incremental value equals pnr.js's full cost() exactly; place(..., {'checkCost': True})
asserts that on every move), the routing graph is built once and cached, and the Dijkstra works on flat arrays with
the same binary heap (same tie-breaking) as pnr.js.
Math.exp / Math.pow come from openclb.jsmath (V8's fdlibm, bit-exact), not from the C runtime.
"""
import math
import re

from . import arch as A
from ..util import Rng, ClbError, js_entries
from .. import jsmath

INF = math.inf


# ---------------------------------------------------------------- netlist
def _net(b):
    if isinstance(b, (int, float)) and not isinstance(b, bool):
        return f'n{b}'
    return b if b in ('0', '1') else 'x'


_RE_IN = re.compile(r'(.*)_(sync|async|posedge|negedge)', re.S)
_RE_OUT = re.compile(r'(.*?)(?:_(sync|async|posedge|negedge))?', re.S)


def loadNetlist(json, top='main'):
    if top is None:
        top = 'main'
    mod = json['modules'].get(top)
    if not mod:
        raise ClbError(f'module {top} not found')
    inputs, outputs, luts, ffs = [], [], [], []
    for name, c in js_entries(mod['cells']):
        k = c['connections']
        typ = c['type']
        if typ == 'IB':
            port = portOfBit(mod, k['P'][0])
            if port == 'CLK':
                continue
            m = _RE_IN.fullmatch(port)
            if not m:
                raise ClbError(f'input port without mode suffix: {port}')
            if m[1] not in A.SOURCES:
                raise ClbError(f'unknown input source: {m[1]} (add it to arch.js SOURCES)')
            inputs.append({'net': _net(k['O'][0]), 'port': port, 'src': A.SOURCES[m[1]], 'mode': m[2]})
        elif typ == 'OB':
            port = portOfBit(mod, k['P'][0])
            m = _RE_OUT.fullmatch(port)
            target = A.outputTarget(m[1])
            if not target:
                raise ClbError(f'unsupported output port: {port}')
            outputs.append({'net': _net(k['I'][0]), 'port': port, 'mode': m[2] or None, 'target': target})
        elif isinstance(typ, str) and re.fullmatch(r'LUT[1-4]', typ):
            n = int(typ[3])
            s = c['parameters']['INIT']
            tt = []
            for i in range(1 << n):
                j = len(s) - 1 - i if isinstance(s, str) else -1
                tt.append(1 if j >= 0 and s[j] == '1' else 0)
            luts.append({'name': name, 'inputs': [_net(k[f'I{i}'][0]) for i in range(n)], 'tt': tt, 'out': _net(k['O'][0])})
        elif typ == 'DFF':
            init = (c.get('parameters') or {}).get('INIT')
            if init and '1' in str(init):
                raise ClbError(f'DFF {name} with INIT=1 is not supported')
            ffs.append({'name': name, 'd': _net(k['D'][0]), 'q': _net(k['Q'][0])})
        else:
            raise ClbError(f'unsupported cell type {typ} ({name})')
    # explicit pin outputs first, then peripheral aliases (TRISxn, TMRnRST) onto the lowest free allowed index
    used = {}
    for o in outputs:
        if o['target']['kind'] == 'pin' and o['target']['index'] is not None:
            if o['target']['index'] in used:
                raise ClbError(f"{o['port']} and {used[o['target']['index']]} both use {A.outName(o['target']['index'])}")
            used[o['target']['index']] = o['port']
    # aliases driven by the same net share one output, as the vendor does (prng-lfsr example: TRISC0 and TRISC1 both on
    # CLBOUTL2)
    aliasOf = {}  # net -> index
    for o in outputs:
        t = o['target']
        if t['kind'] == 'pin' and t['index'] is None:
            rng_ = [8, 9, 10, 11, 12, 13, 14, 15] if t['banks'] == 'H' else list(range(16))
            shared = aliasOf.get(o['net'])
            if shared is not None and shared in rng_:
                t['index'] = shared
                o['shared'] = True
                o['mapping'] = {'signal': t['alias'], 'index': shared, 'out': A.outName(shared), 'firmware': t['firmware'](shared)}
                continue
            n = next((i for i in rng_ if i not in used), None)
            if n is None:
                raise ClbError(f"no free {'CLBOUTH' if t['banks'] == 'H' else 'CLBOUTL/H'} output left for {o['port']}")
            t['index'] = n
            used[n] = o['port']
            aliasOf[o['net']] = n
            o['mapping'] = {'signal': t['alias'], 'index': n, 'out': A.outName(n), 'firmware': t['firmware'](n)}
    return {'inputs': inputs, 'outputs': outputs, 'luts': luts, 'ffs': ffs}


def portOfBit(mod, bit):
    for p, v in js_entries(mod['ports']):
        if any(type(x) is type(bit) and x == bit for x in v['bits']):
            return p
    raise ClbError(f'no port for bit {bit}')


# Reduce a LUT: fold constant inputs, merge duplicate inputs, drop inputs the function ignores.
def simplify(inputs, tt):
    ins, t = list(inputs), list(tt)

    def cofactor(i, v):
        return [t[x] for x in range(len(t)) if ((x >> i) & 1) == v]

    def remove(i, v):
        nonlocal t
        o = []
        for x in range(len(t) >> 1):
            lo, hi = x & ((1 << i) - 1), x >> i
            o.append(t[(hi << (i + 1)) | (v << i) | lo])
        t = o
        del ins[i]

    changed = True
    while changed:
        changed = False
        for i in range(len(ins)):
            if ins[i] in ('0', '1', 'x'):
                remove(i, 1 if ins[i] == '1' else 0)
                changed = True
                break
            j = next((q for q in range(i + 1, len(ins)) if ins[q] == ins[i]), -1)
            if j >= 0:  # input j duplicates i: keep entries where bit j == bit i, then drop j
                o = [x for x in range(len(t)) if ((x >> i) & 1) == ((x >> j) & 1)]
                nt = [None] * (len(t) >> 1)
                for x in o:
                    lo, hi = x & ((1 << j) - 1), x >> (j + 1)
                    nt[(hi << j) | lo] = t[x]
                t = nt
                del ins[j]
                changed = True
                break
            c0, c1 = cofactor(i, 0), cofactor(i, 1)
            if all(v == c1[k] for k, v in enumerate(c0)):
                remove(i, 0)
                changed = True
                break
    return {'inputs': ins, 'tt': t}


# ---------------------------------------------------------------- pack
def pack(nl):
    driverLut = {l['out']: l for l in nl['luts']}
    slotNets = {}
    for i in nl['inputs']:
        slotNets[i['net']] = i
    fanout = {}

    def use(n):
        fanout[n] = fanout.get(n, 0) + 1
    for l in nl['luts']:
        for n in l['inputs']:
            use(n)
    for f in nl['ffs']:
        use(f['d'])
    for o in nl['outputs']:
        use(o['net'])
    bles, absorbed = [], set()  # absorbed: ids of LUT dicts (membership only)
    for f in nl['ffs']:
        l = driverLut.get(f['d'])
        if l and fanout.get(f['d']) == 1:
            fn = {'inputs': l['inputs'], 'tt': l['tt']}
            absorbed.add(id(l))
        elif f['d'] in ('0', '1'):
            fn = {'inputs': [], 'tt': [1 if f['d'] == '1' else 0]}
        else:
            fn = {'inputs': [f['d']], 'tt': [0, 1]}
        bles.append({**simplify(fn['inputs'], fn['tt']), 'ff': True, 'out': f['q'], 'name': f['name']})
    for l in nl['luts']:
        if id(l) not in absorbed:
            bles.append({**simplify(l['inputs'], l['tt']), 'ff': False, 'out': l['out'], 'name': l['name']})
    # outputs fed directly by an input slot need a pass-through BLE
    # o.drv = the net of the BLE that drives the output (o.net itself stays the logical net, for the golden netlist sim)
    for o in nl['outputs']:
        o['drv'] = o['net']
        if o['net'] in slotNets:
            nn = f"{o['net']}$pt_{o['port']}"
            bles.append({'inputs': [o['net']], 'tt': [0, 1], 'ff': False, 'out': nn, 'name': f"pt_{o['port']}"})
            o['drv'] = nn
        elif o['net'] in ('0', '1', 'x'):
            raise ClbError(f"output {o['port']} is constant (not supported, the vendor tool rejects it too)")
    if len(bles) > 128:
        raise ClbError(f'design needs {len(bles)} BLEs, the CLB has 128')
    for i, b in enumerate(bles):
        b['id'] = i
        if len(b['inputs']) > 4:
            raise ClbError(f"BLE {b['name']} has {len(b['inputs'])} inputs")
    bleByNet = {b['out']: b for b in bles}
    for b in bles:
        for n in b['inputs']:
            if n not in bleByNet and n not in slotNets:
                raise ClbError(f"net {n} (input of {b['name']}) has no driver")
    for o in nl['outputs']:
        if o['drv'] not in bleByNet:
            raise ClbError(f"output {o['port']} has no driver")
    return {'bles': bles, 'bleByNet': bleByNet, 'slotNets': slotNets}


# ---------------------------------------------------------------- place
def rng(seed):
    return Rng(seed)


def _cDist(a, b):
    d = abs((a & 7) - (b & 7))
    return min(d, 8 - d)


# rows wrap like columns (measured on silicon, clb-route-test): rows 0 and 15 are neighbours
def _rDist(a, b):
    d = abs((a >> 3) - (b >> 3))
    return min(d, 16 - d)


# NEAR[pa][pb]: the two sites are neighbours or the same (dr <= 1 and dc <= 1, with wrap)
_NEAR = [[_rDist(a, b) <= 1 and _cDist(a, b) <= 1 for b in range(128)] for a in range(128)]


def place(nl, pk, opts=None):
    opts = opts or {}
    R = rng(opts.get('seed') or 1)
    bles, bleByNet = pk['bles'], pk['bleByNet']
    nb = len(bles)
    pos, site = [0] * nb, [-1] * 128
    # initial: honour hard row constraints (software outputs must sit in their row)
    wantRow = [-1] * nb
    for o in nl['outputs']:
        if o['target']['kind'] == 'swout':
            wantRow[bleByNet[o['drv']]['id']] = o['target']['index']
    free = list(range(128))
    # row-constrained BLEs first, or a late one can find its row already full
    for b in [x for x in bles if wantRow[x['id']] >= 0] + [x for x in bles if wantRow[x['id']] < 0]:
        wr = wantRow[b['id']]
        cand = [s for s in free if wr < 0 or (s >> 3) == wr]
        if not cand:
            raise ClbError(f"cannot place {b['name']} in row {wr}")
        s = cand[math.floor(R() * len(cand))]
        pos[b['id']] = s
        site[s] = b['id']
        free = [x for x in free if x != s]
    # cost terms
    conns = []    # [driverBle, sinkBle]
    slotUse = []  # [slotNet, sinkBle]
    for b in bles:
        for n in b['inputs']:
            if n in bleByNet:
                conns.append((bleByNet[n]['id'], b['id']))
            else:
                slotUse.append((n, b['id']))
    pinOuts = [(bleByNet[o['drv']]['id'], o['target']['index']) for o in nl['outputs'] if o['target']['kind'] == 'pin']

    def cost():
        # the cost function of pnr.js, computed from scratch
        c = 0
        rowLineNets = [set() for _ in range(16)]
        for d, s in conns:
            pd, ps = pos[d], pos[s]
            if _NEAR[pd][ps]:
                continue
            c += 1
            rowLineNets[pd >> 3].add(d)
        for st in rowLineNets:
            if len(st) > 6:
                c += 5 * (len(st) - 6)
        rowSlots = [set() for _ in range(16)]
        for n, s in slotUse:
            rowSlots[pos[s] >> 3].add(n)
        for st in rowSlots:
            if len(st) > 4:
                c += 20 * (len(st) - 4)
        for d, r in pinOuts:
            if (pos[d] >> 3) != r:
                c += 1  # (pnr.js also adds d to rowLineNets here, after that term was counted: no effect)
        for i in range(nb):
            if wantRow[i] >= 0 and (pos[i] >> 3) != wantRow[i]:
                c += 1000
        return c

    # ---- incremental form of cost()
    connsOf = [[] for _ in range(nb)]
    for ci, (d, s) in enumerate(conns):
        connsOf[d].append(ci)
        if s != d:
            connsOf[s].append(ci)
    slotsOf = [[] for _ in range(nb)]
    for n, s in slotUse:
        slotsOf[s].append(n)
    pinRowsOf = [[] for _ in range(nb)]
    for d, r in pinOuts:
        pinRowsOf[d].append(r)
    connD = [d for d, _ in conns]
    connS = [s for _, s in conns]
    far = [False] * len(conns)
    farCount = [0] * nb
    rowLine = [0] * 16       # per row: number of drivers in that row with at least one far connection
    slotCnt = [dict() for _ in range(16)]   # per row: slot net -> number of uses
    st = {'T1': 0, 'T4': 0, 'T5': 0}
    for ci in range(len(conns)):
        if not _NEAR[pos[connD[ci]]][pos[connS[ci]]]:
            far[ci] = True
            farCount[connD[ci]] += 1
            st['T1'] += 1
    for i in range(nb):
        if farCount[i]:
            rowLine[pos[i] >> 3] += 1
        for n in slotsOf[i]:
            sc = slotCnt[pos[i] >> 3]
            sc[n] = sc.get(n, 0) + 1
        for r in pinRowsOf[i]:
            if (pos[i] >> 3) != r:
                st['T4'] += 1
        if wantRow[i] >= 0 and (pos[i] >> 3) != wantRow[i]:
            st['T5'] += 1000

    def total():
        c = st['T1'] + st['T4'] + st['T5']
        for v in rowLine:
            if v > 6:
                c += 5 * (v - 6)
        for sc in slotCnt:
            v = len(sc)
            if v > 4:
                c += 20 * (v - 4)
        return c

    def moved(a, sa_old, b, sb_old):
        """pos[a] (and pos[b] if b >= 0) changed from sa_old (sb_old): update the cost terms."""
        old = {a: sa_old}
        if b >= 0:
            old[b] = sb_old
        cis = connsOf[a] if b < 0 else list(dict.fromkeys(connsOf[a] + connsOf[b]))
        drivers = dict.fromkeys(old)
        for ci in cis:
            drivers[connD[ci]] = None
        for d in drivers:
            if farCount[d]:
                rowLine[old.get(d, pos[d]) >> 3] -= 1
        T1 = st['T1']
        for ci in cis:
            f = not _NEAR[pos[connD[ci]]][pos[connS[ci]]]
            if f != far[ci]:
                far[ci] = f
                if f:
                    farCount[connD[ci]] += 1
                    T1 += 1
                else:
                    farCount[connD[ci]] -= 1
                    T1 -= 1
        st['T1'] = T1
        for d in drivers:
            if farCount[d]:
                rowLine[pos[d] >> 3] += 1
        for i, so in old.items():
            ro, rn = so >> 3, pos[i] >> 3
            if ro == rn:
                continue
            for n in slotsOf[i]:
                sc = slotCnt[ro]
                v = sc[n] - 1
                if v:
                    sc[n] = v
                else:
                    del sc[n]
                sc = slotCnt[rn]
                sc[n] = sc.get(n, 0) + 1
            for r in pinRowsOf[i]:
                st['T4'] += (rn != r) - (ro != r)
            w = wantRow[i]
            if w >= 0:
                st['T5'] += 1000 * ((rn != w) - (ro != w))

    check = bool(opts.get('checkCost'))
    cur = total()
    if check:
        assert cur == cost()
    best, bestPos = cur, pos[:]
    iters = opts.get('iters') or 20000 + 400 * nb
    exp, pw = jsmath.exp, jsmath.pow   # V8's fdlibm Math.exp / Math.pow, bit for bit (math.exp/pow differ in the last ulp)
    for it in range(iters):
        T = 2.0 * pw(0.002, it / iters)
        a = math.floor(R() * nb)
        sNew = math.floor(R() * 128)
        sOld = pos[a]
        b = site[sNew]
        if sNew == sOld:
            continue
        pos[a] = sNew; site[sNew] = a; site[sOld] = b
        if b >= 0:
            pos[b] = sOld
        moved(a, sOld, b, sNew)
        c = total()
        if check:
            assert c == cost(), (it, c, cost())
        if c <= cur or R() < exp((cur - c) / T):
            cur = c
            if c < best:
                best = c
                bestPos = pos[:]
        else:
            pos[a] = sOld; site[sOld] = a; site[sNew] = b
            if b >= 0:
                pos[b] = sNew
            moved(a, sNew, b, sOld)
    return {'pos': bestPos, 'cost': best}


# ---------------------------------------------------------------- routing graph
class _Graph:
    """nodes: [{'key', 'cap'}], id: key -> index, out: per node [{'to', 'feat'}] (as pnr.js), plus flat arrays."""
    __slots__ = ('nodes', 'id', 'out', 'cap', 'keys', 'restricted', 'adj')


def buildGraph():
    nodes, id_, out = [], {}, []

    def node(key, cap=1):
        if key not in id_:
            id_[key] = len(nodes)
            nodes.append({'key': key, 'cap': cap})
            out.append([])
        return id_[key]

    def edge(a, b, feat):
        out[a].append({'to': b, 'feat': feat})
    L = A.LINES
    for s in range(32):
        node(f'SLOT{s}', INF)
    for r in range(16):
        for c in range(8):
            node(f'BLE{c},{r}', INF)
    for r in range(16):
        for l in range(4):
            sb = node(f'SIB{r},{l}')
            for s in range(32):
                edge(id_[f'SLOT{s}'], sb, f'ROW_X1R{r}.SIB_IN_{L[l]}.IN{s}')
        for x in range(8):
            ro = node(f'ROWOUT{r},{x}')
            for c in range(8):
                edge(id_[f'BLE{c},{r}'], ro, f'ROW_X1R{r}.ROW_OUT_{L[x]}.BLE_C{c}')
    for q in range(16):
        for x in range(8):
            ri = node(f'ROWIN{q},{x}')
            # ROW_IN code k selects ROW_OUT of row (q + k) mod 16 ("ROW_<k>S"); k = 0 is the own row ("ROW_R")
            for src in range(16):
                k = (src - q + 16) % 16
                edge(id_[f'ROWOUT{src},{x}'], ri, f'ROW_X1R{q}.ROW_IN_{L[x]}.ROW_R_ROW_OUT_{L[x]}' if k == 0
                     else f'ROW_X1R{q}.ROW_IN_{L[x]}.ROW_{k}S_ROW_OUT_{L[x]}')
    for r in range(16):
        for c in range(8):
            for n in range(4):
                li = node(f'LI{c},{r},{n}')
                for name, e in A.LI_MENU[n].items():
                    feat = f'BLE_C{c}R{r}.BLE0_LI{n}.{name}'
                    if e['kind'] == 'sib':
                        edge(id_[f'SIB{r},{n}'], li, feat)
                    # rows wrap like columns (measured on silicon, clb-route-test)
                    elif e['kind'] == 'ble':
                        edge(id_[f"BLE{(c + e['dc'] + 8) % 8},{(r + e['dr'] + 16) % 16}"], li, feat)
                    else:
                        edge(id_[f"ROWIN{(r + e['dr'] + 16) % 16},{L.index(e['line'])}"], li, feat)
    for n in range(16):
        o0, o1 = node(f'OPAD0_{n}'), node(f'OPAD1_{n}')
        for c in range(8):
            edge(id_[f'BLE{c},{n}'], o0, f'OPAD_C8R{n}.OPAD0_O.BLE_C{c}')
            edge(id_[f'BLE{c},{n}'], o1, f'OPAD_C8R{n}.OPAD1_O.BLE_C{c}')
        for x in A.OPAD0_ROW_LINES:
            edge(id_[f'ROWIN{n},{L.index(x)}'], o0, f'OPAD_C8R{n}.OPAD0_O.ROW_R_ROW_IN_{x}')
        for x in A.OPAD1_ROW_LINES:
            edge(id_[f'ROWIN{n},{L.index(x)}'], o1, f'OPAD_C8R{n}.OPAD1_O.ROW_R_ROW_IN_{x}')
    G = _Graph()
    G.nodes, G.id, G.out = nodes, id_, out
    G.cap = [nd['cap'] for nd in nodes]
    G.keys = [nd['key'] for nd in nodes]
    G.restricted = [k.startswith('LI') or k.startswith('OPAD') for k in G.keys]
    G.adj = [[(e['to'], e['feat'], G.restricted[e['to']]) for e in lst] for lst in out]
    return G


_GRAPH = None


def _graph():
    # the graph is never modified by routing: build it once
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = buildGraph()
    return _GRAPH


# ---------------------------------------------------------------- route (PathFinder)
def route(nl, pk, pl, opts=None):
    opts = opts or {}
    G = _graph()
    bles, bleByNet, slotNets = pk['bles'], pk['bleByNet'], pk['slotNets']
    edgeCost = opts.get('edgeCost') or None
    slotOf = {n: i for i, n in enumerate(slotNets)}  # slot net -> slot index
    pos = pl['pos']

    def at(b):
        return pos[b['id']] & 7, pos[b['id']] >> 3
    # nets: source node + sink groups
    nets = {}

    def getNet(n):
        if n not in nets:
            if n in slotNets:
                src = G.id[f'SLOT{slotOf[n]}']
            else:
                c, r = at(bleByNet[n])
                src = G.id[f'BLE{c},{r}']
            nets[n] = {'name': n, 'src': src, 'sinks': []}
        return nets[n]
    for b in bles:
        c, r = at(b)
        for k, n in enumerate(b['inputs']):
            getNet(n)['sinks'].append({'kind': 'li', 'ble': b, 'k': k, 'targets': [G.id[f'LI{c},{r},{p}'] for p in range(4)]})
    for o in nl['outputs']:
        if o['target']['kind'] == 'pin':
            getNet(o['drv'])['sinks'].append({'kind': 'out', 'targets': [G.id[f"OPAD0_{o['target']['index']}"]]})
        if o['target']['kind'] == 'swout':
            getNet(o['drv'])['sinks'].append({'kind': 'out', 'targets': [G.id[f"OPAD1_{o['target']['index']}"]]})
    N = len(G.nodes)
    occ, hist = [0] * N, [0.0] * N
    cap, adj = G.cap, G.adj
    presFac = 0.5
    trees = {}

    def routeNet(net):
        inTree = {net['src']: None}  # node -> {from, feat}
        sinkEnds = []
        for sk in net['sinks']:
            targets = set(sk['targets'])
            # Dijkstra from the whole tree
            dist = [INF] * N
            prev = {}
            heap = []
            # push / pop: the binary heap of pnr.js (same order of equal-cost entries)
            for v in inTree:
                dist[v] = 0
                heap.append((0, v))
                i = len(heap) - 1
                while i > 0:
                    p = (i - 1) >> 1
                    if heap[p][0] <= heap[i][0]:
                        break
                    heap[p], heap[i] = heap[i], heap[p]
                    i = p
            hit = -1
            pf = presFac
            while heap:
                # pop
                top = heap[0]
                last = heap.pop()
                hl = len(heap)
                if hl:
                    heap[0] = last
                    i = 0
                    while True:
                        l = 2 * i + 1
                        r = l + 1
                        m = i
                        if l < hl and heap[l][0] < heap[m][0]:
                            m = l
                        if r < hl and heap[r][0] < heap[m][0]:
                            m = r
                        if m == i:
                            break
                        heap[m], heap[i] = heap[i], heap[m]
                        i = m
                d, v = top
                if d > dist[v]:
                    continue
                if v in targets:
                    hit = v
                    break
                for t, feat, restr in adj[v]:
                    if restr and t not in targets:
                        continue
                    # opts.edgeCost(feature) >= 0: optional bias (q35_route_check.js uses it to steer designs onto
                    # chosen resources)
                    nd = d + edgeCost(feat) if edgeCost else d + 0
                    if t not in inTree:
                        ov = occ[t] + 1 - cap[t]
                        nd = nd + (1 + hist[t]) * (1 + pf * (ov if ov > 0 else 0))
                    else:
                        nd = nd + 0
                    if nd < dist[t]:
                        dist[t] = nd
                        prev[t] = (v, feat)
                        # push
                        heap.append((nd, t))
                        i = len(heap) - 1
                        while i > 0:
                            p = (i - 1) >> 1
                            if heap[p][0] <= heap[i][0]:
                                break
                            heap[p], heap[i] = heap[i], heap[p]
                            i = p
            if hit < 0:
                return None
            v = hit
            while v not in inTree:
                inTree[v] = prev[v]
                v = prev[v][0]
            sinkEnds.append(hit)
        return {'nodes': inTree, 'ends': sinkEnds}

    order = sorted(nets.values(), key=lambda n: -len(n['sinks']))  # stable, as Array.sort
    maxIter = opts.get('maxIter') or 60
    for it in range(maxIter):
        for net in order:
            old = trees.get(net['name'])
            if old:
                for v in old['nodes']:
                    if v != net['src']:
                        occ[v] -= 1
            t = routeNet(net)
            if not t:
                return {'ok': False, 'reason': f"no path for net {net['name']}", 'iter': it}
            trees[net['name']] = t
            for v in t['nodes']:
                if v != net['src']:
                    occ[v] += 1
        over = 0
        for v in range(N):
            if occ[v] > cap[v]:
                over += 1
                hist[v] += occ[v] - cap[v]
        if not over:
            return {'ok': True, 'G': G, 'nets': nets, 'trees': trees, 'iter': it}
        presFac *= 1.6
    return {'ok': False, 'reason': 'congestion not resolved', 'iter': maxIter}


# ---------------------------------------------------------------- emit FASM
def emit(nl, pk, pl, rt):
    bles, slotNets = pk['bles'], pk['slotNets']
    G = rt['G']
    lines = set()
    for s, inp in enumerate(slotNets.values()):
        lines.add(f"PINCFG.IN{s}.MUX[5:0] = 6'b{inp['src']:06b}")
        lines.add(f"PINCFG.IN{s}.SYNCMODE.{inp['mode'].upper()}")
    # which LI pin each BLE input landed on
    pinOf = {}  # (bleId, k) -> pin
    for net in rt['nets'].values():
        t = rt['trees'][net['name']]
        for i, sk in enumerate(net['sinks']):
            if sk['kind'] == 'li':
                pinOf[(sk['ble']['id'], sk['k'])] = int(G.keys[t['ends'][i]].split(',')[2])
        for v, p in t['nodes'].items():
            if p:
                lines.add(p[1])
    pos = pl['pos']
    for b in bles:
        c, r = pos[b['id']] & 7, pos[b['id']] >> 3
        pins = [pinOf.get((b['id'], k)) for k in range(len(b['inputs']))]
        init = 0
        for P in range(16):
            x = 0
            for k, p in enumerate(pins):
                x |= ((P >> p) & 1) << k
            if b['tt'][x]:
                init |= 1 << P
        lines.add(f"BLE_C{c}R{r}.BLE0.LUT.INIT[15:0] = 16'b{init:016b}")
        lines.add(f"BLE_C{c}R{r}.BLE0.FLOPSEL.{'ENABLE' if b['ff'] else 'DISABLE'}")
    for o in nl['outputs']:
        b = pk['bleByNet'][o['drv']]
        c, r = pos[b['id']] & 7, pos[b['id']] >> 3
        kind = o['target']['kind']
        if kind == 'pin':
            lines.add(f"PINCFG.SIG_OUT{o['target']['index']}.SYNCMODE.{(o['mode'] or 'async').upper()}")
        if kind == 'swout':
            if o['mode'] == 'async':
                raise ClbError(f"{o['port']}: software outputs cannot be async (use _sync, _posedge or _negedge)")
            lines.add(f"PINCFG.DATA_OUT{o['target']['index']}.SYNCMODE.{(o['mode'] or 'sync').upper()}")
        if kind == 'irq':
            lines.add(f"INTPAD_C0Y0.OPAD{o['target']['index']}_O.BLE_C{c}R{r}")
    # (JS sorts by UTF-16 code units; the lines are ASCII, where that equals Python's order)
    return '# Created by clb-re/frontend/pnr.js\n' + '\n'.join(sorted(lines)) + '\n'


def placeAndRoute(json, opts=None):
    opts = opts or {}
    nl = loadNetlist(json, opts.get('top'))
    pk = pack(nl)
    last = None
    for attempt in range(opts.get('attempts') or 8):
        pl = place(nl, pk, {'seed': (opts.get('seed') or 1) + attempt * 7919, 'checkCost': opts.get('checkCost')})
        rt = route(nl, pk, pl, opts)
        if rt['ok']:
            return {'fasm': emit(nl, pk, pl, rt), 'nl': nl, 'pk': pk, 'pl': pl, 'rt': rt, 'attempt': attempt}
        last = rt
    raise ClbError(f"routing failed: {last['reason']}")
