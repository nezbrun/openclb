"""Cycle simulator for a PIC18-Q35 CLB *bitstream* (418 words), using the decoded format (FORMAT.md).

Port of clb-re/frontend/sim.js. Used as the oracle: our bitstream and the vendor's bitstream for the same design must
produce identical outputs under the same stimulus.

Model per CLB clock cycle (timing measured by single-stepping the CLB clock, clb-example-test timing probe,
2026-11-25):
  1. input slots: raw[src] -> slot value by mode. async: raw (at once); sync: a TWO-stage synchronizer clocked by
     the CLB clock (stage1 <- raw, sync <- stage1, as on the PIC16F131xx); posedge: sync & !prev_sync;
     negedge: !sync & prev_sync.
  2. combinational settle: BLE outputs (LUT or FF per FLOPSEL), iterated to a fixed point
  3. outputs: the output "sync" stages work in the system-clock domain, so at CLB-cycle resolution pin outputs
     (async or sync) and software outputs show this cycle's value.
     Pin outputs in POSEDGE/NEGEDGE mode emit a pulse ONE SYSTEM CLOCK wide (measured on hardware: 15.6 ns at
     64 MHz, clb-edge-test), far shorter than a CLB cycle. So `pin[n]` (the level seen by sampling) is 0 for them,
     and `pinPulse[n]` = 1 in the cycle where the level changes in the selected direction (what a timer or
     CLC counting the output sees). Software outputs in edge mode latch (sticky) until firmware clears them.
  4. clock edge: every FF <= its LUT value (step(raw, True): FFs held at 0, as in the first two CLB clocks after
     CLBEN = 1; the input synchronizers still clock)
Unconnected LUT inputs (code 0) and codes 12-15 read 0 (measured). Neighbours and ROW_N/ROW_S lines wrap at the
top and bottom rows, like columns (measured, clb-route-test). FFs start at 0.

Implementation note: every LUT input, pad and IRQ source is resolved once per bitstream to a fixed index into one
value array (LUT outputs, FF outputs, slots, constant 0); the settle loop then runs in the same order with the same
in-place updates as sim.js, so the results are identical.
"""
from . import arch as A
from ..util import OrderedSet


def decode(w):
    def base(r):
        return 34 + 24 * r
    slots = [{'src': w[s] & 63, 'mode': (w[s] >> 6) & 7} for s in range(32)]
    rows = []
    for r in range(16):
        b = base(r)
        rows.append({
            'sib': [w[b] & 31, (w[b] >> 5) & 31, w[b + 1] & 31, (w[b + 1] >> 5) & 31],
            'lut': list(w[b + 2:b + 10]),
            'lisel': [[(v >> (4 * n)) & 15 for n in range(4)] for v in w[b + 10:b + 18]],
            'comb': [(w[b + 18] >> c) & 1 for c in range(8)],
            'rowOut': [(w[b + 19] >> (3 * x)) & 7 for x in range(5)] + [(w[b + 20] >> (3 * x)) & 7 for x in range(3)],
            'rowIn': [(w[b + 21] >> (4 * x)) & 15 for x in range(4)] + [(w[b + 22] >> (4 * x)) & 15 for x in range(4)],
            'opad0': w[b + 23] & 15, 'pinMode': (w[b + 23] >> 4) & 7, 'opad1': (w[b + 23] >> 8) & 15,
            'swMode': (w[b + 23] >> 12) & 7,
        })
    irq = [w[32] & 255, w[32] >> 8, w[33] & 255, w[33] >> 8]
    return {'slots': slots, 'rows': rows, 'irq': irq}


# value array layout
_LUT, _FF, _SLOT, _ZERO = 0, 128, 256, 288


class _Sim:
    __slots__ = ('step', 'errors', 'decoded')


def createSim(words):
    d = decode(words)
    rows = d['rows']
    V = [0] * 289   # lutv (r*8+c), ff (r*8+c), slot values, constant 0

    def bleOut(c, r):
        return (_LUT if rows[r]['comb'][c] else _FF) + r * 8 + c

    def rowOutVal(k, x):
        return bleOut(rows[k]['rowOut'][x], k)

    # ROW_IN code k: ROW_OUT of row (q + k) mod 16, i.e. k rows "south" with wrap; 0 = own row
    # (FASM "ROW_<k>S_ROW_OUT_x" / "ROW_R_ROW_OUT_x"; verified against routed.v by tools/check_buses.js)
    def rowInVal(q, x):
        return rowOutVal((q + rows[q]['rowIn'][x]) % 16, x)

    liErrors = []

    def liVal(c, r, n):
        code = rows[r]['lisel'][c][n]
        if code == 0 or code >= 12:
            return _ZERO
        e = A.LI_BY_CODE[n].get(code)
        if not e:
            liErrors.append(f'unknown LI{n} code {code} at C{c}R{r}')
            return _ZERO
        if e['kind'] == 'sib':
            return _SLOT + rows[r]['sib'][n]
        if e['kind'] == 'ble':
            return bleOut((c + e['dc'] + 8) % 8, (r + e['dr'] + 16) % 16)
        return rowInVal((r + e['dr'] + 16) % 16, A.LINES.index(e['line']))

    # per BLE (r outer, c inner, as sim.js): (lut index, LI0..LI3 source indices, lut value)
    bleTab = []
    for r in range(16):
        for c in range(8):
            bleTab.append((r * 8 + c, liVal(c, r, 0), liVal(c, r, 1), liVal(c, r, 2), liVal(c, r, 3), rows[r]['lut'][c]))

    def padSrc(o, n):
        # codes 9-12 = ROW_IN_A..D of row n; 13-15 read 0 (measured for both pads)
        return _ZERO if o == 0 else bleOut(o - 1, n) if o <= 8 else rowInVal(n, o - 9) if o <= 12 else _ZERO
    pinSrc = [padSrc(rows[n]['opad0'], n) for n in range(16)]
    swSrc = [padSrc(rows[n]['opad1'], n) for n in range(16)]
    irqSrc = [bleOut(i % 8, i >> 3) if (i >> 3) < 16 else None for i in d['irq']]
    pinMode = [rows[n]['pinMode'] for n in range(16)]
    swMode = [rows[n]['swMode'] for n in range(16)]
    slotSrc = [s['src'] for s in d['slots']]
    slotMode = [s['mode'] for s in d['slots']]

    stage1, syncReg, prevSync = [0] * 32, [0] * 32, [0] * 32
    edge1, edge2 = [0] * 32, [0] * 32   # this slot's edge output 1 and 2 cycles ago
    st = {'pinPrev': [0] * 16, 'swPrev': [0] * 16}
    swSticky = [0] * 16
    errors = OrderedSet()

    def step(raw, hold=False):
        for s in range(32):
            mode = slotMode[s]
            now = 1 if raw(slotSrc[s]) else 0
            # edge modes: an edge is suppressed when the same detector fired two cycles earlier (measured: on input
            # that alternates every cycle the detector fires every other edge)
            V[_SLOT + s] = (now if mode == 0 else syncReg[s] if mode == 1
                            else (syncReg[s] & ~prevSync[s] & ~edge2[s] & 1) if mode == 3
                            else (~syncReg[s] & prevSync[s] & ~edge2[s] & 1) if mode == 7 else 0)
        for e in liErrors:
            errors.add(e)
        # settle combinational logic
        changed, it = True, 0
        while changed and it < 64:
            it += 1
            changed = False
            for i, a, b, c, dd, lut in bleTab:
                v = (lut >> (V[a] | (V[b] << 1) | (V[c] << 2) | (V[dd] << 3))) & 1
                if v != V[i]:
                    V[i] = v
                    changed = True
        if changed:
            errors.add('combinational logic did not settle (loop?)')
        # outputs
        pinNow = [V[x] for x in pinSrc]
        swNow = [V[x] for x in swSrc]
        pinPrev, swPrev = st['pinPrev'], st['swPrev']
        # pin output modes (U23 6:4): async and sync = now (sync works in the system-clock domain), posedge/negedge =
        # a pulse in the cycle the level changes. Software outputs (U23 14:12): now; POSEDGE (2) / NEGEDGE (6) set a
        # sticky bit (cleared by software).
        for n in range(16):
            m = swMode[n]
            if m == 2:
                swSticky[n] |= swNow[n] & ~swPrev[n] & 1
            if m == 6:
                swSticky[n] |= ~swNow[n] & swPrev[n] & 1
        irq = []
        for x in irqSrc:
            if x is None:
                raise TypeError("Cannot read properties of undefined (reading 'comb')")   # as sim.js
            irq.append(V[x])
        out = {
            # edge modes: the 1-system-clock pulse is never sampled
            'pin': [v if pinMode[n] in (0, 1) else 0 for n, v in enumerate(pinNow)],
            'pinPulse': [(v & ~pinPrev[n] & 1) if pinMode[n] == 3 else (~v & pinPrev[n] & 1) if pinMode[n] == 7 else 0
                         for n, v in enumerate(pinNow)],
            'swout': [swSticky[n] if (swMode[n] & 2) else v for n, v in enumerate(swNow)],
            'irq': irq,
        }
        # clock edge
        if hold:
            for i in range(128):
                V[_FF + i] = 0
        else:
            V[_FF:_FF + 128] = V[_LUT:_LUT + 128]
        for s in range(32):
            m = slotMode[s]
            edge2[s] = 0 if hold else edge1[s]
            edge1[s] = 0 if hold or (m != 3 and m != 7) else V[_SLOT + s]
            # hold: the first clocks after CLBEN = 1 clock neither the FFs nor the input synchronizers
            prevSync[s] = 0 if hold else syncReg[s]
            syncReg[s] = 0 if hold else stage1[s]
            stage1[s] = 0 if hold else (1 if raw(slotSrc[s]) else 0)
        st['pinPrev'], st['swPrev'] = pinNow, swNow
        return out

    sim = _Sim()
    sim.step, sim.errors, sim.decoded = step, errors, d
    return sim


# What to compare for a list of output targets ([{kind,index}]): a pin output is observed both as its sampled level
# (`pin`) and as its edge pulses (`pinPulse`).
def observables(targets):
    out = []
    for o in targets:
        out.append({'kind': o['kind'], 'index': o['index']})
        if o['kind'] == 'pin':
            out.append({'kind': 'pinPulse', 'index': o['index']})
    return out


def xorshift_bits(seed):
    """the stimulus generator of sim.js compare() / threeway.js: s = seed >>> 0 (0 stays 0); each call -> s & 1"""
    s = int(seed) & 0xFFFFFFFF

    def rnd():
        nonlocal s
        s = (s ^ (s << 13)) & 0xFFFFFFFF
        s ^= s >> 17
        s = (s ^ (s << 5)) & 0xFFFFFFFF
        return s & 1
    return rnd


# Compare two bitstreams on the given outputs ([{kind,index}]) for `cycles` random cycles over `sources`.
def compare(wordsA, wordsB, targets, sources, cycles=2000, seed=1):
    rnd = xorshift_bits(seed)
    a, b, outputs = createSim(wordsA), createSim(wordsB), observables(targets)
    for t in range(cycles):
        raw = {}
        for src in sources:
            raw[src] = rnd()

        def f(x, raw=raw):
            return raw.get(x) or 0
        oa, ob = a.step(f), b.step(f)
        for o in outputs:
            if oa[o['kind']][o['index']] != ob[o['kind']][o['index']]:
                return {'ok': False, 'cycle': t, 'output': o, 'a': oa[o['kind']][o['index']], 'b': ob[o['kind']][o['index']],
                        'errorsA': list(a.errors), 'errorsB': list(b.errors)}
    return {'ok': True, 'errorsA': list(a.errors), 'errorsB': list(b.errors)}
