"""Placement for the PIC16F131xx / PIC16F132xx CLB (port of clb-re/frontend16/pnr16.js): netlist
(netsim.loadNetlist16) -> FASM for assemble.py. Same random draws in the same order as the JS, so for the same netlist,
device and seed the FASM is identical.

There is no routing. Each LUT input letter X (A..D) can read only:
  BLE 8X..8X+7, input slot 4X..4X+3, CLBSWIN 8X..8X+7, or one of two counter selects X1/X2 (any COUNT_IS_n).
So placement = choosing a BLE index for every BLE, a slot number for every input, and a LUT pin permutation per
BLE, such that each LUT reads each of its signals through a distinct letter that can see it. Also:
  PPS output r  <- a BLE in 4r..4r+3          IRQ k <- a BLE in 8k..8k+7
  counter STOP / RESET <- any BLE (so input / constant / counter nets get a pass-through or constant BLE)

  pack   : LUTs + DFFs -> BLEs (LUT4 + FF), pass-through and constant BLEs where a BLE driver is required
  place  : simulated annealing over BLE sites and slot numbers; the cost is the number of violated constraints,
           with the best LUT pin permutation chosen per BLE. If no zero-cost placement is found, a pass-through
           BLE is inserted for a conflicting signal and placement runs again.
  emit   : FASM in the synthesizer's spelling

Data structures are the JS objects as dicts (a BLE is {'inputs', 'tt', 'ff', 'out', 'name', 'id', 'targets', 'ok'}).
"""
import math
import re

from . import arch as A
from ..util import ClbError
from ._js import v8_sort, js_keys
from ..util import Rng


def _perms():   # all injective maps of up to 4 inputs onto letters 0..3, by input count
    out = [[[]], [], [], [], []]

    def rec(pre, n):
        if len(pre) == n:
            out[n].append(pre[:])
            return
        for x in range(4):
            if x not in pre:
                pre.append(x)
                rec(pre, n)
                pre.pop()

    for n in range(1, 5):
        rec([], n)
    return out


PERMS = _perms()


# Reduce a LUT: fold constant inputs, merge duplicate inputs, drop inputs the function ignores.
# (frontend/pnr.js simplify, which pnr16.js imports)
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
            if ins[i] == '0' or ins[i] == '1' or ins[i] == 'x':
                remove(i, 1 if ins[i] == '1' else 0)
                changed = True
                break
            j = -1
            for jj in range(i + 1, len(ins)):
                if ins[jj] == ins[i]:
                    j = jj
                    break
            if j >= 0:   # input j duplicates i: keep entries where bit j == bit i, then drop j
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
            if all(v == c1[k] if k < len(c1) else False for k, v in enumerate(c0)):
                remove(i, 0)
                changed = True
                break
    return {'inputs': ins, 'tt': t}


# ---------------------------------------------------------------- pack
# Sites (BLE numbers) a BLE may occupy because of what it drives: PPS output r -> 4r..4r+3, IRQ k -> 8k..8k+7,
# output enable: PIC16F131xx -> 3, 7, ... 31 (CLBPPSCONn.OESEL, set by firmware);
#                PIC16F132xx -> header module field f (PPS_OEn: f = 16 + n; CLBSWOUTk: f = k): BLE C<f/6>R1..R7,
#                               i.e. column floor(f/6), rows 1..7 (row 0 cannot be selected). Measured, experiment 3.
# allowedOf(targets) = 32 flags, the intersection.
DEVICE = 'pic16f131xx'                    # set by placeAndRoute


def modField(t):
    return 16 + t['index'] if t['kind'] == 'oe' else t['index']


def sitesOf(t):
    """The BLEs that may drive output target t: the chip's rule (_sitesOf), narrowed to one by (* clb_ble = N *)."""
    base = _sitesOf(t)
    f = t.get('ble_fix')
    if f is None:
        return base
    if f not in base:
        raise ClbError(f"{t.get('port')}: (* clb_ble = {f} *) is not possible on the {DEVICE.upper()}: this output can "
                       f"only come from BLE {', '.join(str(s) for s in base)}")
    return [f]


def _sitesOf(t):
    k = t['kind']
    if k == 'pin':
        return [4 * t['index'] + i for i in range(4)]
    if k == 'irq':
        return [8 * t['index'] + i for i in range(8)]
    if k == 'ble':
        return t.get('sites') or [t['index']]   # PIC16F131xx peripheral input read from a BLE (CLB_TMR0_IN ...)
    if DEVICE == 'pic16f132xx':
        c = math.floor(modField(t) / 6)
        return [4 * r + c for r in range(1, 8)]
    if k == 'swout':
        raise ClbError('software outputs exist only on the PIC16F132xx')
    return [3, 7, 11, 15, 19, 23, 27, 31]


def ANY():
    return [True] * A.NBLE


def allowedOf(targets):
    ok = ANY()
    for t in targets:
        s = set(sitesOf(t))
        for i in range(A.NBLE):
            if i not in s:
                ok[i] = False
    return ok


def pack(nl):
    driverLut = {l['out']: l for l in nl['luts']}
    slotNets, swinNets, countNets = {}, {}, {}
    for i in nl['inputs']:
        if i['mode'] == 'direct':
            swinNets[i['net']] = i['swin']
        else:
            slotNets[i['net']] = i
    cnt = nl['counters'][0] if nl['counters'] else None
    if cnt:
        for k, n in enumerate(cnt['is']):
            if n:
                countNets[n] = k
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
    if cnt:
        use(cnt['stop'])
        use(cnt['reset'])

    bles, absorbed = [], set()

    def add(b):
        b['id'] = len(bles)
        bles.append(b)
        return b

    for f in nl['ffs']:
        l = driverLut.get(f['d'])
        if l and fanout.get(f['d']) == 1:
            fn = {'inputs': l['inputs'], 'tt': l['tt']}
            absorbed.add(id(l))
        elif f['d'] in ('0', '1', 'x'):
            fn = {'inputs': [], 'tt': [1 if f['d'] == '1' else 0]}
        else:
            fn = {'inputs': [f['d']], 'tt': [0, 1]}
        add({**simplify(fn['inputs'], fn['tt']), 'ff': True, 'out': f['q'], 'name': f['name']})
    for l in nl['luts']:
        if id(l) not in absorbed:
            add({**simplify(l['inputs'], l['tt']), 'ff': False, 'out': l['out'], 'name': l['name']})
    bleByNet = {b['out']: b for b in bles}

    # a BLE that outputs `net` (the net itself if a BLE drives it; else a pass-through or constant BLE, shared)
    helpers = {}

    def bleFor(net, why):
        if net in bleByNet:
            return bleByNet[net]
        if net in helpers:
            return helpers[net]
        if net in ('0', '1', 'x'):
            b = add({'inputs': [], 'tt': [1 if net == '1' else 0], 'ff': False, 'out': f'$const{net}', 'name': f'const_{net}'})
        elif net in slotNets or net in swinNets or net in countNets:
            b = add({'inputs': [net], 'tt': [0, 1], 'ff': False, 'out': f'{net}$pt', 'name': f'pt_{why}'})
        else:
            raise ClbError(f'net {net} ({why}) has no driver')
        helpers[net] = b
        return b

    # output, IRQ and output-enable targets: each BLE may serve at most one PPS output, plus IRQs and output enables
    # whose allowed sites include its site
    targetsOf = {}   # ble id -> [targets]
    for o in nl['outputs']:
        b = bleFor(o['net'], o['port'])

        def fits(bb, t):
            ts = targetsOf.get(bb['id']) or []
            if t['kind'] == 'pin' and any(x['kind'] == 'pin' for x in ts):
                return False
            return any(allowedOf([t] + ts))

        if not fits(b, o['target']):
            b = add({'inputs': [b['out']], 'tt': [0, 1], 'ff': False, 'out': f"{b['out']}$pt_{o['port']}",
                     'name': f"pt_{o['port']}"})
        targetsOf[b['id']] = (targetsOf.get(b['id']) or []) + [o['target']]
        o['drvBle'] = b
    if cnt:
        cnt['stopBle'] = bleFor(cnt['stop'], 'counter STOP')
        cnt['resetBle'] = bleFor(cnt['reset'], 'counter RESET')
    for b in bles:
        b['targets'] = targetsOf.get(b['id']) or []
        b['ok'] = allowedOf(b['targets'])
    bleByNet = {b['out']: b for b in bles}

    # a LUT that reads two CLBSWIN bits of the same group cannot see both: route the extra ones through pass-throughs
    swinPt = {}
    for b in list(bles):
        seen = set()
        new_inputs = []
        for n in b['inputs']:
            if n not in swinNets:
                new_inputs.append(n)
                continue
            g = swinNets[n] >> 3
            if g not in seen:
                seen.add(g)
                new_inputs.append(n)
                continue
            if n not in swinPt:
                swinPt[n] = add({'inputs': [n], 'tt': [0, 1], 'ff': False, 'out': f'{n}$swpt',
                                 'name': f'pt_swin{swinNets[n]}', 'ok': ANY(), 'targets': []})
            new_inputs.append(swinPt[n]['out'])
        b['inputs'] = new_inputs
    return finishPack({'bles': bles, 'slotNets': slotNets, 'swinNets': swinNets, 'countNets': countNets, 'cnt': cnt})


def finishPack(pk):
    bles, slotNets, swinNets, countNets = pk['bles'], pk['slotNets'], pk['swinNets'], pk['countNets']
    if len(bles) > A.NBLE:
        raise ClbError(f'design needs {len(bles)} BLEs, the CLB has {A.NBLE}')
    pk['bleByNet'] = {b['out']: b for b in bles}
    for b in bles:
        if len(b['inputs']) > 4:
            raise ClbError(f"BLE {b['name']} has {len(b['inputs'])} inputs")
        for n in b['inputs']:
            if n not in pk['bleByNet'] and n not in slotNets and n not in swinNets and n not in countNets:
                raise ClbError(f"net {n} (input of {b['name']}) has no driver")
    if len(slotNets) > A.NSLOT:
        raise ClbError(f'design needs {len(slotNets)} input slots, the CLB has {A.NSLOT}')
    pk['slotList'] = list(slotNets.keys())
    pk['slotIdx'] = {n: i for i, n in enumerate(pk['slotList'])}
    return pk


# ---------------------------------------------------------------- place
def rng(seed):
    return Rng(seed)


def letterOf(pk, pos, slotOf, net):
    """Per BLE: the letter each input may use (-1 = any: counter outputs), given the current placement."""
    if net in pk['bleByNet']:
        return pos[pk['bleByNet'][net]['id']] >> 3
    if net in pk['slotNets']:
        return slotOf[pk['slotIdx'][net]] >> 2
    if net in pk['swinNets']:
        return pk['swinNets'][net] >> 3
    return -1   # COUNT_IS_n: any letter, through that letter's counter selects


def evaluate(pk, pos, slotOf, csel):
    """Choose each BLE's pin permutation; returns {cost, perm[], sel[letter] = [k...], bad: [[ble, inputIndex]]}.
    csel (8 entries, letter x select i at 2x + i): the COUNT_IS value each counter select carries (-1 = unused). It is
    part of the annealing state (place()), so a design whose BLEs read many counter values can find an assignment that
    a greedy, BLE-by-BLE choice misses (Microchip's ultrasonic led_all_counts example: 8 values on all 8 selects)."""
    bles = pk['bles']
    cost = 0
    perm, bad = [None] * len(bles), []
    sel = [[k for k in (csel[2 * x], csel[2 * x + 1]) if k >= 0] for x in range(4)]
    countNets = pk['countNets']
    for b in bles:
        if not b['ok'][pos[b['id']]]:
            cost += 2
        ins = b['inputs']
        want = [letterOf(pk, pos, slotOf, n) for n in ins]

        def fits(j, x):
            return want[j] == x if want[j] >= 0 else (countNets.get(ins[j]) in sel[x])

        best, bestC = None, 1e9
        for p in PERMS[len(ins)]:
            c = 0
            for j in range(len(p)):
                if not fits(j, p[j]):
                    c += 1
            if c < bestC:
                bestC, best = c, p
                if c == 0:
                    break
        perm[b['id']] = best
        for j, x in enumerate(best):
            if not fits(j, x):
                bad.append([b, j])
        cost += bestC
    return {'cost': cost, 'perm': perm, 'sel': sel, 'bad': bad}


def initialCsel(pk, R):
    """initial counter-select assignment: every COUNT_IS value the design reads once, spare selects repeat them"""
    used = list(dict.fromkeys(pk['countNets'].values()))
    csel = [-1] * 8
    if not used:
        return csel
    if len(used) > 8:
        raise ClbError('more than 8 counter values')
    order = v8_sort(list(range(8)), lambda a, b: R() - 0.5)
    for i, slot in enumerate(order):
        csel[slot] = used[i % len(used)]
    return csel


# ---- fast cost (the annealing loop only needs evaluate(...).cost): the same sum, computed from per-input letter masks.
# A BLE's term = min over PERMS[n] of the inputs whose letter is not allowed = what evaluate() adds for it.
_MINCOST = {}


def _min_cost(key):
    """key: n | masks (4 bits per input, input j at bits 4 + 4j)"""
    n = key & 7
    masks = [(key >> (4 + 4 * j)) & 15 for j in range(n)]
    best = 1e9
    for p in PERMS[n]:
        c = 0
        for j in range(n):
            if not (masks[j] >> p[j]) & 1:
                c += 1
        if c < best:
            best = c
            if c == 0:
                break
    _MINCOST[key] = best
    return best


def _cost_model(pk):
    """Per BLE: (id, ok flags, n, [(kind, ref, shift)]); kind 0 = BLE driver id, 1 = slot index, 2 = fixed letter,
    3 = counter value. Same precedence as letterOf."""
    rows = []
    bbn, sn, wn, cn, si = pk['bleByNet'], pk['slotNets'], pk['swinNets'], pk['countNets'], pk['slotIdx']
    for b in pk['bles']:
        ins = []
        for j, net in enumerate(b['inputs']):
            sh = 4 + 4 * j
            if net in bbn:
                ins.append((0, bbn[net]['id'], sh))
            elif net in sn:
                ins.append((1, si[net], sh))
            elif net in wn:
                ins.append((2, wn[net] >> 3, sh))
            else:
                ins.append((3, cn.get(net), sh))
        rows.append((b['id'], b['ok'], len(b['inputs']), tuple(ins)))
    return rows


def _fast_cost(rows, pos, slotOf, csel):
    # counter value k -> mask of letters whose selects carry it
    cm = {}
    for x in range(4):
        for k in (csel[2 * x], csel[2 * x + 1]):
            if k >= 0:
                cm[k] = cm.get(k, 0) | (1 << x)
    memo = _MINCOST
    cost = 0
    for bid, ok, n, ins in rows:
        if not ok[pos[bid]]:
            cost += 2
        if n:
            key = n
            for kind, ref, sh in ins:
                if kind == 0:
                    key |= (1 << (pos[ref] >> 3)) << sh
                elif kind == 1:
                    key |= (1 << (slotOf[ref] >> 2)) << sh
                elif kind == 2:
                    key |= (1 << ref) << sh
                else:
                    key |= cm.get(ref, 0) << sh
            c = memo.get(key)
            cost += c if c is not None else _min_cost(key)
    return cost


def place(pk, seed=1, iters=None):
    R = rng(seed or 1)
    n = len(pk['bles'])
    NB, NS = A.NBLE, A.NSLOT
    pos, site = [None] * n, [-1] * NB
    # initial: the most constrained BLEs (outputs, IRQs, output enables) first, onto their allowed sites
    order = sorted(pk['bles'], key=lambda b: sum(1 for v in b['ok'] if v))
    for b in order:
        cand = [s for s in range(NB) if b['ok'][s] and site[s] < 0]
        if not cand:
            cand = [s for s in range(NB) if site[s] < 0]
        s = cand[math.floor(R() * len(cand))]
        pos[b['id']] = s
        site[s] = b['id']
    nslot = len(pk['slotList'])
    slotOf, slotSite = [None] * nslot, [-1] * NS
    freeSlots = v8_sort(list(range(NS)), lambda a, b: R() - 0.5)
    for i in range(nslot):
        slotOf[i] = freeSlots[i]
        slotSite[freeSlots[i]] = i

    csel = initialCsel(pk, R)
    hasCnt = len(pk['countNets']) > 0
    usedK = list(dict.fromkeys(pk['countNets'].values()))
    rows = _cost_model(pk)
    cur = _fast_cost(rows, pos, slotOf, csel)
    best, bestPos, bestSlot, bestCsel = cur, pos[:], slotOf[:], csel[:]
    iters = iters or 4000 + 600 * n
    exp, pw = math.exp, math.pow
    nUsedK = len(usedK)
    for it in range(iters):
        if not best > 0:
            break
        T = 1.5 * pw(0.01, it / iters)
        u = R()
        if hasCnt and u < 0.15:                         # counter selects: swap two, or put another used value on one
            a, b = math.floor(R() * 8), math.floor(R() * 8)
            oa, ob = csel[a], csel[b]
            if R() < 0.5:
                csel[a] = ob
                csel[b] = oa
            else:
                csel[a] = usedK[math.floor(R() * nUsedK)]
            c = _fast_cost(rows, pos, slotOf, csel)
            if c <= cur or R() < exp((cur - c) / T):
                cur = c
                if c < best:
                    best, bestPos, bestSlot, bestCsel = c, pos[:], slotOf[:], csel[:]
            else:
                csel[a] = oa
                csel[b] = ob
        elif nslot and u < 0.35:                         # move/swap an input slot
            i, sNew = math.floor(R() * nslot), math.floor(R() * NS)
            sOld, j = slotOf[i], slotSite[sNew]
            if sNew == sOld:
                continue
            slotOf[i] = sNew
            slotSite[sNew] = i
            slotSite[sOld] = j
            if j >= 0:
                slotOf[j] = sOld
            c = _fast_cost(rows, pos, slotOf, csel)
            if c <= cur or R() < exp((cur - c) / T):
                cur = c
                if c < best:
                    best, bestPos, bestSlot, bestCsel = c, pos[:], slotOf[:], csel[:]
            else:
                slotOf[i] = sOld
                slotSite[sOld] = i
                slotSite[sNew] = j
                if j >= 0:
                    slotOf[j] = sNew
        else:                                            # move/swap a BLE
            a, sNew = math.floor(R() * n), math.floor(R() * NB)
            sOld, b = pos[a], site[sNew]
            if sNew == sOld:
                continue
            pos[a] = sNew
            site[sNew] = a
            site[sOld] = b
            if b >= 0:
                pos[b] = sOld
            c = _fast_cost(rows, pos, slotOf, csel)
            if c <= cur or R() < exp((cur - c) / T):
                cur = c
                if c < best:
                    best, bestPos, bestSlot, bestCsel = c, pos[:], slotOf[:], csel[:]
            else:
                pos[a] = sOld
                site[sOld] = a
                site[sNew] = b
                if b >= 0:
                    pos[b] = sNew
    return {'pos': bestPos, 'slotOf': bestSlot, 'csel': bestCsel, 'cost': best,
            'ev': evaluate(pk, bestPos, bestSlot, bestCsel)}


def repair(pk, pl, nl):
    """Insert a pass-through BLE, either
     - for a BLE off its allowed sites (output/IRQ/output-enable): the pass-through takes over those targets (pinned),
       and the logic BLE is freed;
     - else for one conflicting input, so the signal can arrive through another group."""
    ev, pos = pl['ev'], pl['pos']
    off = next((b for b in pk['bles'] if not b['ok'][pos[b['id']]]), None)
    if off:
        pt = {'inputs': [off['out']], 'tt': [0, 1], 'ff': False, 'out': f"{off['out']}$opt{len(pk['bles'])}",
              'name': f"pt_out_{off['name']}", 'ok': off['ok'], 'targets': off['targets'], 'id': len(pk['bles'])}
        pk['bles'].append(pt)
        for o in nl['outputs']:
            if o['drvBle'] is off:
                o['drvBle'] = pt
        off['ok'] = ANY()
        off['targets'] = []
        finishPack(pk)
        return
    if not ev['bad']:
        raise ClbError(f"placement failed ({pl['cost']} unmet constraints, nothing to repair)")
    b, j = ev['bad'][0]
    net = b['inputs'][j]
    pt = {'inputs': [net], 'tt': [0, 1], 'ff': False, 'out': f"{net}$rp{len(pk['bles'])}",
          'name': f"pt_repair_{b['name']}", 'ok': ANY(), 'targets': [], 'id': len(pk['bles'])}
    pk['bles'].append(pt)
    b['inputs'] = list(b['inputs'])
    b['inputs'][j] = pt['out']
    finishPack(pk)


# ---------------------------------------------------------------- emit
def bleName(s):
    return f'BLE_C{s % 4}R{s >> 2}'


LET = A.LETTERS


def emit(nl, pk, pl, clkdiv=None):
    pos, slotOf, ev = pl['pos'], pl['slotOf'], pl['ev']
    L = []

    # counter selects: letter x, select 1/2 -> COUNT_IS value
    def selName(x, k):
        s = ev['sel'][x]
        return f"{LET[x]}{(s.index(k) if k in s else -1) + 1}"

    for b in pk['bles']:
        s, p = pos[b['id']], ev['perm'][b['id']]
        # INIT over letters: entry e (bit x = letter x) = tt[ index over the BLE's own inputs ]; unused letters read 0,
        # but their entries are filled with the same value (don't care) like the vendor tool does.
        init = 0
        for e in range(16):
            idx = 0
            for j, x in enumerate(p):
                idx |= ((e >> x) & 1) << j
            if b['tt'][idx]:
                init |= 1 << e
        L.append(f"{bleName(s)}.BLE0.LUT.INIT[15:0] = 16'b{format(init, '016b')}")
        L.append(f"{bleName(s)}.BLE0.FLOPSEL.{'ENABLE' if b['ff'] else 'DISABLE'}")
        for j, net in enumerate(b['inputs']):
            x = p[j]
            if net in pk['bleByNet']:
                src = bleName(pos[pk['bleByNet'][net]['id']])
            elif net in pk['slotNets']:
                src = f"IN{slotOf[pk['slotIdx'][net]]}"
            elif net in pk['swinNets']:
                src = f"CLBSWIN{pk['swinNets'][net]}"
            else:
                src = f"COUNT_IS_{selName(x, pk['countNets'].get(net))}"
            L.append(f'{bleName(s)}.BLE0_LI{x}.{src}')
    for i, net in enumerate(pk['slotList']):
        inp, s = pk['slotNets'][net], slotOf[i]
        L.append(f"PINCFG.IN{s}.MUX[5:0] = 6'b{format(inp['src'], '06b')}" if DEVICE == 'pic16f132xx'
                 else f"PINCFG.IN{s}.MUX[4:0] = 5'b{format(inp['src'], '05b')}")
        L.append(f"PINCFG.IN{s}.SYNCMODE.{inp['mode'].upper()}")
    for o in nl['outputs']:
        s = pos[o['drvBle']['id']]
        t = o['target']
        if t['kind'] == 'pin':
            L.append(f"OPAD_C4R{t['index']}.OPAD0_O.BLE_C{s - 4 * t['index']}")
        elif t['kind'] == 'ble':
            continue   # read by the peripheral straight from the BLE: nothing to configure
        elif t['kind'] == 'oe' or t['kind'] == 'swout':
            # PIC16F131xx OE: not in the bitstream (firmware selects the BLE). PIC16F132xx: header module field (row
            # select).
            f = modField(t)
            if DEVICE == 'pic16f132xx':
                L.append(f'MODULE_OUT_C{math.floor(f / 6)}R8.OPAD{f % 6}_O.BLE_R{s >> 2}')
            continue
        else:   # vendor spelling: site row 2k+1; a BLE in row 2k is "BLE_Cc_N"
            local = s - 8 * t['index']
            L.append(f"INTPAD_C5R{2 * t['index'] + 1}.OPAD0_O.BLE_C{local & 3}{'_N' if local < 4 else ''}")
    if pk['cnt']:
        L.append('CNT_X0R1.MOD_CTRL.ENABLE')
        L.append(f"CNT_X0R1.CNT0_RESET.{bleName(pos[pk['cnt']['resetBle']['id']])}")
        L.append(f"CNT_X0R1.CNT0_STOP.{bleName(pos[pk['cnt']['stopBle']['id']])}")
        for x, ks in enumerate(ev['sel']):
            for i, k in enumerate(ks):
                L.append(f'CNT_X0R1.COUNT_IS_{LET[x]}{i + 1}.COUNT_IS_{k}')
    L.append(f'SYSCFG.CLKDIV.DIV{clkdiv or 1}')
    return '\n'.join(L) + '\n'


_RE_CLKDIV = re.compile(r'syscfg\.clkdiv\.DIV(\d+)', re.ASCII)


def clkdivOf(json, top='main'):
    """Clock divider from the top module's attribute (* syscfg.clkdiv.DIV<n> *), as the CLB Synthesizer writes it."""
    top = top or 'main'
    m0 = json['modules'].get(top)
    attrs = (m0 and m0.get('attributes')) or {}
    for k in js_keys(attrs):
        m = _RE_CLKDIV.fullmatch(k)
        if m:
            return int(m[1])
    return 1


def placeAndRoute(json, opts=None, device=None, top=None, seed=None, clkdiv=None):
    """Netlist (Yosys JSON dict) -> {'nl', 'pk', 'pl', 'fasm', 'attempt', 'repairs', 'clkdiv', 'oe', 'trig', 'periph',
    'device'} (pnr16.js placeAndRoute(json, {device, top, seed, clkdiv}); options as keywords or an opts dict)."""
    global DEVICE
    from .netsim import loadNetlist16
    o = dict(opts or {})
    device, top, seed, clkdiv = (device or o.get('device'), top or o.get('top'), seed or o.get('seed'),
                                 clkdiv or o.get('clkdiv'))
    DEVICE = device or 'pic16f131xx'
    nl = loadNetlist16(json, top, DEVICE)
    pk = pack(nl)
    pl, attempt, repairs = None, 0, 0
    while True:
        attempt = 0
        while attempt < 6:
            pl = place(pk, seed=(seed or 1) + 7919 * attempt + 104729 * repairs)
            if pl['cost'] == 0:
                break
            attempt += 1
        if pl['cost'] == 0:
            break
        if len(pk['bles']) >= A.NBLE:
            raise ClbError(f"placement failed ({pl['cost']} unmet constraints, {len(pk['bles'])} BLEs)")
        repair(pk, pl, nl)
        repairs += 1
    clkdiv = clkdiv or clkdivOf(json, top)
    # output enables: which BLE (3, 7, ... 31) carries PPS_OEn; the firmware selects it at run time
    # peripheral inputs read from a BLE: which one the placer chose (the firmware selects it, e.g. T1CLK = 18 + b)
    for o in nl['outputs']:
        if o['target']['kind'] == 'ble' and o['target'].get('sites'):
            o['target']['index'] = pl['pos'][o['drvBle']['id']]
    periph = [{'port': o['port'], 'ble': o['target']['index'], 'firmware': o['target']['firmware'](o['target']['index'])}
              for o in nl['outputs'] if o['target']['kind'] == 'ble' and o['target'].get('bleOf')]
    oe = [{'out': o['target']['index'], 'ble': pl['pos'][o['drvBle']['id']], 'port': o['port'],
           'fixed': o['target'].get('ble_fix') is not None}
          for o in nl['outputs'] if o['target']['kind'] == 'oe']
    # PIC16F132xx peripheral trigger lines (CLB_TRIG<k>, TMR<d>CLK, CLBSWOUT12..15): which line, from which BLE
    trig = [{'line': o['target']['trig'], 'ble': pl['pos'][o['drvBle']['id']], 'port': o['port']}
            for o in nl['outputs'] if 'trig' in o['target']]
    return {'nl': nl, 'pk': pk, 'pl': pl, 'fasm': emit(nl, pk, pl, clkdiv), 'attempt': attempt, 'repairs': repairs,
            'clkdiv': clkdiv, 'oe': oe, 'trig': trig, 'periph': periph, 'device': DEVICE}
