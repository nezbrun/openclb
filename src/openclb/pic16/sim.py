"""Cycle simulator for a PIC16F131xx / PIC16F132xx CLB *bitstream* (port of clb-re/frontend16/sim16.js; decode in
clb-re/FORMAT-16f13145.md). It is the oracle for the back end: a bitstream must behave like its netlist (netsim.py)
under the same stimulus.

Model per BLE_clk cycle (the clock divider only sets how often BLE_clk ticks, so it does not appear here):
  1. input slots: raw[src] -> slot value by mode. The synchronizer has TWO stages (measured on the PIC16F13145,
     ..\\16f13145-001-clb step test): async = raw now; sync = raw from two clock edges ago;
     posedge = sync & !prev_sync; negedge = !sync & prev_sync (prev_sync = sync one edge earlier).
  2. CLBSWIN bits feed the LUT-input muxes directly. raw('SWIN<n>') is the value the LUTs see in this cycle.
     (On silicon a CLBSWIN write is seen from the 2nd BLE_clk after the write; BUSY clears after the 3rd.)
  3. counter outputs: COUNT_IS_n = (count == n), from the count register.
  4. combinational settle: BLE outputs (LUT or FF per flop select), iterated to a fixed point.
  5. outputs: PPS output r = BLE 4r + col (no output sync/edge stage in the PIC16 bitstream); IRQ k = BLE 8k + i.
     An IRQ flag (CLB1IFk) is set by a rising edge of the IRQ level (measured).
  6. clock edge: counter (synchronous; RESET wins over STOP; else count+1 mod 8 unless STOP: measured),
     every FF <= its LUT value, slot synchronizers shift.
Unconnected LUT inputs (code 31) read 0. FFs and the counter start at 0.
"""
from . import arch as A
from ..util import ClbError
from .assemble import assemble, posLUT, posLI, posFS, CNT, NBITS, DEVICES, HDR_FIELD, MOD_SWOUT, MOD_OE
from ..util import Rng, OrderedSet


def deviceOf(words):
    """Device from the length: 102 words = pic16f131xx (PIC16F13145), 108 = pic16f132xx (PIC16F13276: 84-bit header +
    the same 1428-bit core, see clb-re/FORMAT-16f13276.md)."""
    if len(words) == 102:
        return 'pic16f131xx'
    if len(words) == 108:
        return 'pic16f132xx'
    raise ClbError(f'PIC16F131xx/132xx bitstreams have 102 or 108 words, got {len(words)}')


device_of = deviceOf


def allBits(words):
    return [(words[p // 14] >> (p % 14)) & 1 for p in range(len(words) * 14)]


def bitsOf(words):
    """the 1428-bit core (the whole PIC16F131xx stream; PIC16F132xx bits 84..1511)"""
    h = DEVICES[deviceOf(words)]['header']
    return allBits(words)[h:h + NBITS]


def decode(words):
    device = deviceOf(words)
    hb = allBits(words)[:DEVICES[device]['header']]
    b = bitsOf(words)

    def get(ps):
        v = 0
        for j, p in enumerate(ps):
            v |= b[p] << j
        return v

    def liPos(n, x):
        return [posLI(n, x, j) for j in range(5)]

    bles = []
    for n in range(A.NBLE):
        bles.append({
            'lut': get([posLUT(n, i) for i in range(16)]),
            'li': [get(liPos(n, x)) for x in range(4)],
            'ff': b[posFS(n)],
        })
    slots, warnings = [], []
    for s in range(A.NSLOT):
        n, x = 32 + (s >> 2), s % 4
        # mode bit2..0 in nibble bits 1..3; nibble bit 0 = source bit 5 on the PIC16F132xx (6-bit sources), unused on
        # the 131xx
        hi = b[posLUT(n, 4 * x)]
        slots.append({'src': get(liPos(n, x)) | ((hi << 5) if device == 'pic16f132xx' else 0),
                      'mode': get([posLUT(n, 4 * x + k) for k in (3, 2, 1)])})
        if hi and device != 'pic16f132xx':
            warnings.append(f'slot {s}: nibble bit 0 set (never seen)')
    outputs, irq = [], []
    for r in range(A.NOUT):
        col = get([posLI(36, r >> 1, 2 * (r & 1) + j) for j in (0, 1)])
        outputs.append({'col': col, 'ble': 4 * r + col})
    for k in range(A.NIRQ):
        local = get([posLI(36, k, 4), posLUT(36, 4 * k), posLUT(36, 4 * k + 1)])
        irq.append({'local': local, 'ble': 8 * k + local})
    sel = {k: get(ps) for k, ps in CNT['SEL'].items()}
    counter = {'ctrl': get(CNT['CTRL']), 'reset': get(CNT['RESET']), 'stop': get(CNT['STOP']), 'sel': sel}
    counter['enabled'] = counter['ctrl'] == 0
    if counter['ctrl'] != 0 and counter['ctrl'] != 7:
        warnings.append(f"counter control {format(counter['ctrl'], 'b')} (only 000 and 111 seen)")
    clkdiv = 1 << get([posLI(38, 0, j) for j in (0, 1, 2)])
    # PIC16F132xx header: 24 module-output fields (silicon, experiment 3). Field f = 6c + i: row r = 1..7 -> BLE 4r + c,
    # 0 = off. Fields 0..15 = CLBSWOUT0..15, 16..23 = CLBPPS_OE0..7. Bits 12-13 of each header word are unused.
    modules = []
    if len(hb):
        used = set()
        for f in range(24):
            ps = HDR_FIELD(f)
            used.update(ps)
            row = 0
            for j, p in enumerate(ps):
                row |= hb[p] << j
            modules.append({'row': row, 'ble': 4 * row + f // 6 if row else -1})
        for p, v in enumerate(hb):
            if v and p not in used:
                warnings.append(f'header bit {p} set (unused bit)')
    oe0row = modules[MOD_OE(0)]['row'] if modules else 0
    return {'device': device, 'bles': bles, 'slots': slots, 'outputs': outputs, 'irq': irq, 'counter': counter,
            'clkdiv': clkdiv, 'modules': modules, 'oe0row': oe0row, 'warnings': warnings}


def toFasm(d):
    """Decoded configuration -> FASM in the synthesizer's spelling. Re-assembling it must give the same words back:
    any bit outside the decoded fields (or a value the FASM cannot express) shows up as a difference."""
    L, bad = [], []

    def name(n):
        return f'BLE_C{n % 4}R{n >> 2}'

    for n, e in enumerate(d['bles']):
        if e['lut']:
            L.append(f"{name(n)}.BLE0.LUT.INIT[15:0] = 16'b{format(e['lut'], '016b')}")
        L.append(f"{name(n)}.BLE0.FLOPSEL.{'ENABLE' if e['ff'] else 'DISABLE'}")
        for x, code in enumerate(e['li']):
            t = A.li_target(x, code)
            k = t['kind']
            if k == 'ble':
                L.append(f"{name(n)}.BLE0_LI{x}.{name(t['index'])}")
            elif k == 'slot':
                L.append(f"{name(n)}.BLE0_LI{x}.IN{t['index']}")
            elif k == 'swin':
                L.append(f"{name(n)}.BLE0_LI{x}.CLBSWIN{t['index']}")
            elif k == 'count':
                L.append(f"{name(n)}.BLE0_LI{x}.COUNT_IS_{t['sel']}")
            elif k == 'unknown':
                bad.append(f'BLE {n} LI{x} code {code}')
    six = d['device'] == 'pic16f132xx'
    for i, s in enumerate(d['slots']):
        if s['src'] != 31:
            L.append(f"PINCFG.IN{i}.MUX[5:0] = 6'b{format(s['src'], '06b')}" if six
                     else f"PINCFG.IN{i}.MUX[4:0] = 5'b{format(s['src'], '05b')}")
        if s['mode'] not in A.MODE_NAME:
            bad.append(f"slot {i} mode {s['mode']}")
        elif s['mode'] != 1:
            L.append(f"PINCFG.IN{i}.SYNCMODE.{A.MODE_NAME[s['mode']].upper()}")
    for r, o in enumerate(d['outputs']):
        L.append(f"OPAD_C4R{r}.OPAD0_O.BLE_C{o['col']}")
    # vendor spelling: site row 2k+1; local 0..3 (BLE row 2k) is "BLE_Cc_N"
    for k, q in enumerate(d['irq']):
        if q['local']:
            L.append(f"INTPAD_C5R{2 * k + 1}.OPAD0_O.BLE_C{q['local'] & 3}{'_N' if q['local'] < 4 else ''}")
    c = d['counter']
    if c['ctrl'] == 0:
        L.append('CNT_X0R1.MOD_CTRL.ENABLE')
    elif c['ctrl'] != 7:
        bad.append(f"counter control {c['ctrl']}")
    if c['reset']:
        L.append(f"CNT_X0R1.CNT0_RESET.{name(c['reset'])}")
    if c['stop']:
        L.append(f"CNT_X0R1.CNT0_STOP.{name(c['stop'])}")
    for k, v in c['sel'].items():
        if v:
            L.append(f'CNT_X0R1.COUNT_IS_{k}.COUNT_IS_{v}')
    L.append(f"SYSCFG.CLKDIV.DIV{d['clkdiv']}")
    if six:
        for f, m in enumerate(d['modules']):
            if m['row']:
                L.append(f"MODULE_OUT_C{f // 6}R8.OPAD{f % 6}_O.BLE_R{m['row']}")
    return {'fasm': '\n'.join(L) + '\n', 'bad': bad}


def roundTrip(words):
    """Round trip: decode -> FASM -> assemble must reproduce the input words. Returns the differing bit positions."""
    d = decode(words)
    tf = toFasm(d)
    r = assemble(tf['fasm'], d['device'])
    want = allBits(words)
    diff = [p for p in range(len(want)) if r['bits'][p] != want[p]]
    return {'diff': diff, 'bad': tf['bad'] + ['unhandled ' + u for u in r['unhandled']], 'warnings': d['warnings']}


class _Sim:
    __slots__ = ('step', 'errors', 'decoded')

    def __init__(self, step, errors, decoded):
        self.step, self.errors, self.decoded = step, errors, decoded


def createSim(words, counter='reset-first'):
    """Bitstream simulator: .step(raw) -> {'pin', 'irq', 'count', 'ble', 'oe', 'swout'}; .errors (OrderedSet); .decoded.

    counter: counter model, for checking hypotheses against hardware (hwcheck16.js)
      'reset-first' (default): synchronous; RESET wins over STOP
      'stop-first'           : synchronous; STOP wins over RESET
      'async-reset'          : RESET clears the count at once (COUNT_IS_0 in the same cycle), else as 'reset-first'
    """
    d = decode(words)
    cmodel = counter or 'reset-first'
    NB, NS = A.NBLE, A.NSLOT
    ffq, lutv = [0] * NB, [0] * NB
    # two-stage synchronizer per slot (measured on the PIC16F13145): stage1 <- raw, syncReg <- stage1, prevSync <- syncReg
    stage1, syncReg, prevSync = [0] * NS, [0] * NS, [0] * NS
    # edge modes: an edge is suppressed when the same detector fired two clocks earlier (measured on the PIC18F56Q35 and
    # the PIC16F13145 by single-stepping Microchip's examples, 2026-11-25): edge1/edge2 = its output 1 and 2 clocks ago
    edge1, edge2 = [0] * NS, [0] * NS
    st = {'count': 0}
    errors = OrderedSet(d['warnings'])
    bles, slots, cnt = d['bles'], d['slots'], d['counter']
    isff = [e['ff'] for e in bles]

    def bleOut(n):
        return ffq[n] if isff[n] else lutv[n]

    # the constant-0 source (the synthesizer's input port ZERO): PIC16F131xx code 31 (reserved; Microchip's ws2812-matrix
    # example uses it), PIC16F132xx code 39 (VSS)
    zeroSrc = 39 if d['device'] == 'pic16f132xx' else 31

    def rawSlot(raw, src):
        return 0 if src == zeroSrc else (1 if raw(src) else 0)

    targets = [[A.li_target(x, e['li'][x]) for x in range(4)] for e in bles]
    luts = [e['lut'] for e in bles]
    six = d['device'] == 'pic16f132xx'

    def step(raw):
        count = st['count']
        slot = []
        for i, s in enumerate(slots):
            now = rawSlot(raw, s['src'])
            m = s['mode']
            if m == 0:
                v = now
            elif m == 1:
                v = syncReg[i]
            elif m == 3:
                v = syncReg[i] & ~prevSync[i] & ~edge2[i] & 1
            elif m == 7:
                v = ~syncReg[i] & prevSync[i] & ~edge2[i] & 1
            else:
                errors.add(f'slot {i}: unknown mode {m}')
                v = 0
            slot.append(v)

        def liVal(n, x):
            t = targets[n][x]
            k = t['kind']
            if k == 'ble':
                return bleOut(t['index'])
            if k == 'slot':
                return slot[t['index']]
            if k == 'swin':
                return 1 if raw(A.swin_key(t['index'])) else 0
            if k == 'count':
                if not cnt['enabled']:
                    errors.add(f"BLE {n} reads {t['sel']} but the counter is disabled")
                return 1 if count == cnt['sel'][t['sel']] else 0
            if k == 'none':
                return 0
            errors.add(f"BLE {n} LI{x}: unknown code {t['code']}")
            return 0

        changed, it = True, 0
        while changed:
            it += 1
            if not it <= 64:   # `it++ < 64`
                break
            changed = False
            for n in range(NB):
                idx = liVal(n, 0) | (liVal(n, 1) << 1) | (liVal(n, 2) << 2) | (liVal(n, 3) << 3)
                v = (luts[n] >> idx) & 1
                if v != lutv[n]:
                    lutv[n] = v
                    changed = True
            if cmodel == 'async-reset' and cnt['enabled'] and count != 0 and bleOut(cnt['reset']):
                count = 0
                changed = True
        if changed:
            errors.add('combinational logic did not settle (loop?)')
        # ble: every BLE output, for checks of signals the bitstream does not route itself (output enables: an SFR picks
        # the BLE). PIC16F132xx: oe = CLBPPS_OE0..7, swout = CLBSWOUT0..15 (header fields; an unselected one is 0)
        mods = d['modules']

        def mod(f):
            return bleOut(mods[f]['ble']) if mods[f]['row'] else 0

        out = {'pin': [bleOut(o['ble']) for o in d['outputs']], 'irq': [bleOut(q['ble']) for q in d['irq']],
               'count': count,
               'ble': [bleOut(n) for n in range(NB)],
               'oe': [mod(MOD_OE(n)) for n in range(8)] if six else [],
               'swout': [mod(MOD_SWOUT(k)) for k in range(16)] if six else []}
        # clock edge
        if cnt['enabled']:
            rst, stp = bleOut(cnt['reset']), bleOut(cnt['stop'])
            if cmodel == 'stop-first':
                if not stp:
                    count = 0 if rst else (count + 1) & 7
            elif rst:
                count = 0
            elif not stp:
                count = (count + 1) & 7
        for n in range(NB):
            ffq[n] = lutv[n]
        for i, s in enumerate(slots):
            edge2[i] = edge1[i]
            edge1[i] = slot[i] if s['mode'] == 3 or s['mode'] == 7 else 0
            prevSync[i] = syncReg[i]
            syncReg[i] = stage1[i]
            stage1[i] = rawSlot(raw, s['src'])
        st['count'] = count
        return out

    return _Sim(step, errors, d)


def rng(seed):
    """xorshift32, returns a float in [0, 1)"""
    return Rng(seed)


def _at(arr, i):
    """arr[i] as JS reads it (undefined -> None) for lists and sparse dicts"""
    if arr is None:
        raise TypeError('cannot read an output kind the simulator does not have')
    if isinstance(arr, dict):
        return arr.get(i)
    if isinstance(i, int) and 0 <= i < len(arr):
        return arr[i]
    return None


def compareSims(a, b, targets, keys, cycles=3000, seed=1):
    """Run two simulators (anything with step(raw)) side by side on `targets` ([{kind, index}]).
    Stimulus: every 64 cycles each key gets a new probability of being 1 (2 %, 50 % or 98 %), so inputs also hold
    steady for long runs. Plain 50 % noise rarely lets counters or state machines get far (e.g. a counter whose
    reset is an input almost never reaches 6 or 7)."""
    rnd = rng(seed)
    P = [0.02, 0.5, 0.98]
    prob = {}
    for t in range(cycles):
        if t % 64 == 0:
            for k in keys:
                prob[k] = P[int(rnd() * 3)]
        raw = {}
        for k in keys:
            raw[_raw_key(k)] = 1 if rnd() < prob[k] else 0

        def f(k, raw=raw):
            return raw.get(_raw_key(k), 0) or 0

        oa, ob = a.step(f), b.step(f)
        for o in targets:
            va, vb = _at(oa.get(o['kind']), o['index']), _at(ob.get(o['kind']), o['index'])
            if va != vb:
                return {'ok': False, 'cycle': t, 'output': o, 'a': va, 'b': vb}
    return {'ok': True}


def _raw_key(k):
    """JS object keys are strings: raw[31] and raw['31'] are the same entry. Keys here are ints (source codes) or
    'SWIN<n>'; a numeric string is folded onto the int so both spellings hit the same entry."""
    if isinstance(k, str) and k.isdigit() and k.isascii() and (k == '0' or k[0] != '0'):
        return int(k)
    return k
