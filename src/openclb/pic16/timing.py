"""Timing estimate for a placed PIC16F131xx CLB design, calibrated on the CLB Synthesizer's own timing reports
(port of clb-re/frontend16/timing16.js, including its --calibrate, --selftest and --measured-check logic).

Model (per supply voltage): a register-to-register path costs
    start[kind] + LUT * (number of LUT levels) + end[kind]
where start kinds are a BLE flip-flop (DFF), an input slot in sync or edge mode (IN_SYNC, IN_EDGE) or a software input
(CLBSWIN), and end kinds a BLE flip-flop (DFF, 0 by definition) or the counter's STOP/RESET (CNT). Every BLE on the path
counts as one LUT level, including the flip-flop's own LUT and pass-through BLEs, as in the vendor reports.
Max clock = 1 / worst path, capped like the vendor reports (60 / 75 / 75 MHz).
Async input slots and output pins are not timed (the vendor reports skip them too). Paths that start at the hardware
counter's COUNT_IS outputs never appear in the vendor reports; they are ASSUMED to launch like a flip-flop.

The vendor estimates are conservative: the free-running test design (12-bit counter) is estimated well below 16 MHz at
3.3 V but counted exactly at 16 MHz on the EV06M52A, and failed at 32 MHz.

analyze() also serves the Q35 estimate (openclb.q35.timing): it reads the pack and netlist through _g(), so they can be
dicts (as here) or objects with attributes.
"""
import json as _json
import math
import os
import re

from ._js import to_fixed, num_str
from ..util import js_round

# From `node timing16.js --calibrate` (2026-11-24): 234 paths in the 31 sample reports that have sequential paths. ns.
# Residuals: 1V8 -18..+12, 3V3 -7..+4, 5V0 -3..+2 ns. CNT start = DFF start (assumed, see above).
MODEL = {
    '1V8': {'LUT': 65.4, 'start': {'DFF': 14.8, 'IN_SYNC': -8.8, 'IN_EDGE': -15.9, 'CLBSWIN': 6.0, 'CNT': 14.8},
            'end': {'DFF': 0, 'CNT': 70.8}, 'capMHz': 60},
    '3V3': {'LUT': 25.5, 'start': {'DFF': 7.1, 'IN_SYNC': -2.0, 'IN_EDGE': -5.6, 'CLBSWIN': 2.7, 'CNT': 7.1},
            'end': {'DFF': 0, 'CNT': 23.1}, 'capMHz': 75},
    '5V0': {'LUT': 16.1, 'start': {'DFF': 4.7, 'IN_SYNC': -2.2, 'IN_EDGE': -3.8, 'CLBSWIN': 1.1, 'CNT': 4.7},
            'end': {'DFF': 0, 'CNT': 13.4}, 'capMHz': 75},
}
VOLTS = ['1V8', '3V3', '5V0']

# Measured on silicon (2026-11-26, Digital Discovery at 800 MS/s, room temperature; clb-re/tools/speed16.js design,
# see the handoff "PIC16F13145 speed test"): the worst LUT-level delay seen at the pins, per supply voltage. A path
# of N LUT levels (counted as above) is taken as N * LUT; clock-to-out and setup are inside the per-level figure.
# This reproduces every pass/fail of the 5- and 8-level flip-flop paths at 2, 4, 8, 16 and 32 MHz on both chips,
# e.g. 3.3 V: 8 levels = 86 ns (fails at 62.5 ns, passes at 125 ns); 1.8 V: 8 levels = 252 ns (1.8 % of cycles
# wrong at 250 ns). Values from the slower PIC16F13145; the PIC16F13276 is 0-10 % faster. Inputs and the counter
# end use the vendor model's ratios (assumed, not measured): IN_* start 0, CNT end 0.9 levels.
# Typical silicon only: not a worst-case (temperature, process) figure. 5 V was not measured.
MEASURED = {
    '1V8': 31.5, '2V0': 25.0, '2V2': 20.8, '2V5': 16.7, '2V7': 14.6, '3V0': 12.5, '3V3': 10.8,
}
MVOLTS = list(MEASURED.keys())


def measuredModel():
    return {v: {'LUT': MEASURED[v], 'start': {'DFF': 0, 'IN_SYNC': 0, 'IN_EDGE': 0, 'CLBSWIN': 0, 'CNT': 0},
                'end': {'DFF': 0, 'CNT': 0.9 * MEASURED[v]}, 'capMHz': 32} for v in MVOLTS}


def analyzeMeasured(pk, nl):
    """typical-silicon estimate per measured voltage: {'3V3': {ns, mhz, path, levels}, ...}"""
    m, out = measuredModel(), {}
    for v in MVOLTS:
        out[v] = analyze(pk, nl, {'1V8': m[v], '3V3': m[v], '5V0': m[v]})['3V3']
    return out


_MISSING = object()


def _g(o, k, default=None):
    """o.k for a dict or an attribute object (the PIC16 pack is dicts; the Q35 pack may be either)"""
    if o is None:
        return default
    if isinstance(o, dict):
        return o.get(k, default)
    return getattr(o, k, default)


def _map_get(m, k):
    if m is None:
        return None
    return m.get(k)


def _map_has(m, k):
    return m is not None and k in m


def _div(a, b):
    """JS a / b for the cases the analysis can meet (b = 0 -> +-Infinity)"""
    if b == 0:
        if a == 0 or a != a:
            return float('nan')
        return math.copysign(float('inf'), a) * (math.copysign(1.0, b) if isinstance(b, float) else 1.0)
    return a / b


def _jsmin(a, b):
    if a != a or b != b:
        return float('nan')
    return a if a <= b else b


def analyze(pk, nl, model=None):
    """Worst register-to-register path in a packed + placed design (pnr pack result). Returns per voltage
    {ns, mhz, path: [element names], levels} (levels = LUT levels of the worst path)."""
    model = model or MODEL
    slotMode = {}
    for i in _g(nl, 'inputs') or []:
        if _g(i, 'mode') != 'direct':
            slotMode[_g(i, 'net')] = _g(i, 'mode')
    netNames = _g(nl, 'netNames')
    bleByNet, slotNets = _g(pk, 'bleByNet'), _g(pk, 'slotNets')
    swinNets, countNets = _g(pk, 'swinNets'), _g(pk, 'countNets')

    # Verilog signal name where Yosys kept one; generated logic is just "LUT", inserted pass-throughs "LUT(pass-through)"
    def sig(b):
        s = netNames.get(_g(b, 'out')) if netNames else None
        if s:
            return s
        nm = _g(b, 'name')
        return 'pass-through' if re.match(r'pt_', nm) else '' if nm.startswith('$') else nm

    def name(b):
        s = sig(b)
        return f"DFF({s or _g(b, 'name')})" if _g(b, 'ff') else f'LUT({s})' if s else 'LUT'

    out = {}
    for v in VOLTS:
        M = model[v]
        start, end, LUT = M['start'], M['end'], M['LUT']
        # arrival at each BLE's LUT output: {t, path} (combinational BLEs only; FF outputs are launch points)
        memo, visiting = {}, set()

        def src(net):             # arrival of a signal at a LUT input
            if _map_has(bleByNet, net):
                b = bleByNet[net]
                return {'t': start['DFF'], 'path': [name(b)]} if _g(b, 'ff') else lutOut(b)
            if _map_has(slotNets, net):
                m = slotMode.get(net)
                if m == 'async':
                    return None
                return {'t': start['IN_SYNC'] if m == 'sync' else start['IN_EDGE'],
                        'path': [f"IN({_g(slotNets[net], 'port')})"]}
            if _map_has(swinNets, net):
                return {'t': start['CLBSWIN'], 'path': [f'CLBSWIN{num_str(swinNets[net])}']}
            if _map_has(countNets, net):
                return {'t': start['CNT'], 'path': [f'COUNT_IS_{num_str(countNets[net])}']}
            return None

        def lutIn(b):             # latest input of BLE b's LUT
            best = None
            for n in _g(b, 'inputs'):
                a = src(n)
                if a and (not best or a['t'] > best['t']):
                    best = a
            return best

        def lutOut(b):
            k = id(b)
            if k in memo:
                return memo[k]
            if k in visiting:
                return None       # combinational loop: not timed
            visiting.add(k)
            a = lutIn(b)
            r = {'t': a['t'] + LUT, 'path': a['path'] + [name(b)]} if a else None
            visiting.discard(k)
            memo[k] = r
            return r

        worst = None

        def consider(a, endName, endT):
            nonlocal worst
            if a and (not worst or a['t'] + endT > worst['ns']):
                worst = {'ns': a['t'] + endT, 'path': a['path'] + [endName]}

        for b in _g(pk, 'bles'):
            if _g(b, 'ff'):           # into a flip-flop: its own LUT is one level
                a = lutIn(b)
                consider({'t': a['t'] + LUT, 'path': a['path'] + ['LUT']} if a else None, name(b), end['DFF'])
        cnt = _g(pk, 'cnt')
        if cnt:
            for what, b in (('STOP', _g(cnt, 'stopBle')), ('RESET', _g(cnt, 'resetBle'))):
                a = {'t': start['DFF'], 'path': [name(b)]} if _g(b, 'ff') else lutOut(b)
                consider(a, f'COUNTER.{what}', end['CNT'])
        if worst:
            out[v] = {'ns': worst['ns'], 'mhz': _jsmin(M['capMHz'], _div(1000, worst['ns'])), 'path': worst['path'],
                      'levels': sum(1 for p in worst['path'] if p.startswith('LUT'))}
        else:
            out[v] = {'ns': 0, 'mhz': M['capMHz'], 'path': [], 'levels': 0}
    return out


def analyzeBitstream(words, model=None):
    """The same analysis on any bitstream (decoded): builds a pack-like view of the BLEs, slots and counter it uses."""
    from .sim import decode
    from . import arch as A
    d = decode(words)
    bles = []
    for n, e in enumerate(d['bles']):
        inputs = []
        for x, code in enumerate(e['li']):
            t = A.li_target(x, code)
            if t['kind'] == 'ble':
                inputs.append('b' + str(t['index']))
            elif t['kind'] == 'slot':
                inputs.append('s' + str(t['index']))
            elif t['kind'] == 'swin':
                inputs.append('w' + str(t['index']))
            elif t['kind'] == 'count':
                inputs.append('c' + str(d['counter']['sel'][t['sel']]))
        bles.append({'name': f'BLE{n}', 'ff': bool(e['ff']) and e['lut'] != 0, 'inputs': inputs, 'out': 'b' + str(n),
                     'used': e['lut'] != 0})
    used = [b for b in bles if b['used'] or any(o['used'] and b['out'] in o['inputs'] for o in bles)]
    slotNets, swinNets, countNets, inputs = {}, {}, {}, []
    for i, s in enumerate(d['slots']):
        if s['src'] == 31:
            continue
        mode = A.MODE_NAME.get(s['mode']) or 'sync'
        slotNets['s' + str(i)] = {'port': f'IN{i}_{mode}'}
        inputs.append({'net': 's' + str(i), 'mode': mode})
    for n in range(32):
        swinNets['w' + str(n)] = n
    for k in range(8):
        countNets['c' + str(k)] = k
    pk = {'bles': used, 'bleByNet': {b['out']: b for b in used}, 'slotNets': slotNets, 'swinNets': swinNets,
          'countNets': countNets,
          'cnt': {'stopBle': bles[d['counter']['stop']], 'resetBle': bles[d['counter']['reset']]}
          if d['counter']['enabled'] else None}
    return analyze(pk, {'inputs': inputs}, model)


def _fmt(m):
    return to_fixed(m, 0) if m >= 10 else to_fixed(m, 1)


def report(t, tm=None):
    lines = ['timing estimate (vendor-calibrated, conservative): max CLB clock '
             + ', '.join(f"{v} {_fmt(t[v]['mhz'])} MHz" for v in VOLTS)]
    if tm and len(t['3V3']['path']):
        lines.append('  measured typical silicon (room temp., worst LUT delay seen; not a guaranteed figure): '
                     + ', '.join(f"{v} {_fmt(tm[v]['mhz'])} MHz" for v in ('3V3', '2V5', '1V8')))
    if len(t['3V3']['path']):
        lines.append(f"  worst path ({t['3V3']['levels']} LUT levels, {to_fixed(t['3V3']['ns'], 0)} ns at 3V3): "
                     + ' -> '.join(t['3V3']['path']))
    else:
        lines.append('  no register-to-register paths (combinational design)')
    return '\n'.join(lines)


# ---------------------------------------------------------------- calibration from the vendor reports
_RE_MAXCLK = re.compile(r'\|(\dV\d)\|([\d.]+) MHz\|', re.ASCII)
_RE_VOLT = re.compile(r'### (\dV\d)', re.ASCII)
_RE_PATH = re.compile(r'\s*(\d+) ns: (.*)', re.ASCII)


def readReports(dirname):
    rows, maxclk = [], []
    for d in sorted(os.listdir(dirname)):
        f = os.path.join(dirname, d, 'timing.md')
        if not os.path.exists(f):
            continue
        with open(f, encoding='utf-8', newline='') as fh:
            t = fh.read()
        volt = None
        for m in _RE_MAXCLK.finditer(t):
            maxclk.append({'d': d, 'v': m[1], 'mhz': float(m[2])})
        for line in re.split(r'\r?\n', t):
            m = _RE_VOLT.match(line)
            if m:
                volt = m[1]
            elif line.startswith('## ') and not re.search('sync-sync', line, re.I):
                volt = None
            elif volt and (m := _RE_PATH.fullmatch(line)):
                els = [e for e in re.split(r'\s+\S+\s+', m[2]) if re.match('[A-Z]', e)]

                def kind(e):
                    return ('DFF' if e.startswith('DFF_') else 'CNT' if e.startswith('CLB_COUNTER')
                            else 'CLBSWIN' if e.startswith('CLBSWIN') else 'IN_SYNC' if e.endswith('_SYNC')
                            else 'IN_EDGE' if re.search(r'_(POSEDGE|NEGEDGE)$', e) else '?')
                rows.append({'d': d, 'v': volt, 'ns': int(m[1]), 'start': kind(els[0]), 'end': kind(els[-1]),
                             'luts': sum(1 for e in els if e.startswith('LUT'))})
    return {'rows': rows, 'maxclk': maxclk}


def fit(rows):
    """least squares: ns = LUT*n + start[s] + end[e] (end DFF = 0)"""
    vars_ = ['LUT', 's:DFF', 's:IN_SYNC', 's:IN_EDGE', 's:CLBSWIN', 'e:CNT']

    def x(r):
        return [r['luts'] if k == 'LUT' else 1 if k == 's:' + r['start'] else 1 if k == 'e:' + r['end'] else 0
                for k in vars_]

    n = len(vars_)
    Am = [[0] * n for _ in range(n)]
    b = [0] * n
    for r in rows:
        xi = x(r)
        for i in range(n):
            b[i] += xi[i] * r['ns']
            for j in range(n):
                Am[i][j] += xi[i] * xi[j]
    for i in range(n):
        Am[i][i] += 1e-9
    for i in range(n):                    # Gauss-Jordan
        p = i
        for k in range(i + 1, n):
            if abs(Am[k][i]) > abs(Am[p][i]):
                p = k
        Am[i], Am[p] = Am[p], Am[i]
        b[i], b[p] = b[p], b[i]
        for k in range(n):
            if k != i:
                f = Am[k][i] / Am[i][i]
                for j in range(i, n):
                    Am[k][j] -= f * Am[i][j]
                b[k] -= f * b[i]
    c = {k: b[i] / Am[i][i] for i, k in enumerate(vars_)}
    res = []
    for r in rows:
        s = 0
        for i, xi in enumerate(x(r)):
            s = s + xi * c[vars_[i]]
        res.append(r['ns'] - s)
    return {'c': c, 'res': res}


def calibrate(samples_dir, log=print):
    """timing16.js --calibrate: fit the coefficients from every sample's timing.md, print residuals"""
    rr = readReports(samples_dir)
    rows, maxclk = rr['rows'], rr['maxclk']
    log(f"{len(rows)} vendor paths from {len(set(r['d'] for r in rows))} reports")
    out = {}
    for v in VOLTS:
        rv = [r for r in rows if r['v'] == v]
        fr = fit(rv)
        c, res = fr['c'], fr['res']

        def r1(x):
            return num_str(js_round(x * 10) / 10)

        mx = max([m['mhz'] for m in maxclk if m['v'] == v], default=float('-inf'))
        log(f"'{v}': {{ LUT: {r1(c['LUT'])}, start: {{ DFF: {r1(c['s:DFF'])}, IN_SYNC: {r1(c['s:IN_SYNC'])}, "
            f"IN_EDGE: {r1(c['s:IN_EDGE'])}, CLBSWIN: {r1(c['s:CLBSWIN'])}, CNT: {r1(c['s:DFF'])} }}, end: {{ DFF: 0, "
            f"CNT: {r1(c['e:CNT'])} }}, capMHz: {num_str(mx)} }},"
            f"   // {len(rv)} paths, residual {r1(min(res, default=float('inf')))}..{r1(max(res, default=float('-inf')))} ns")
        out[v] = fr
    return out


def _stats(a):
    a.sort()
    return (f'min {to_fixed(a[0], 2)}, median {to_fixed(a[len(a) >> 1], 2)}, max {to_fixed(a[-1], 2)}',
            (a[0], a[len(a) >> 1], a[-1]))


def selftest(samples_dir, log=print):
    """timing16.js --selftest: our placement of each vendor netlist: our estimate vs the vendor's Max Clk.
    Returns {'vendor_bitstream': (min, median, max), 'our_placement': (min, median, max)} (ratios to the report)."""
    from .pnr import placeAndRoute
    maxclk = readReports(samples_dir)['maxclk']
    rv, ro = [], []
    log('design                     vendor report | model on vendor bitstream | model on our placement (3V3)')
    for d in sorted(os.listdir(samples_dir)):
        sj = os.path.join(samples_dir, d, 'build', 'synth.json')
        bj = os.path.join(samples_dir, d, 'build', 'bitstream.json')
        if not os.path.exists(sj):
            continue
        vend = next((m for m in maxclk if m['d'] == d and m['v'] == '3V3'), None)
        if not vend:
            continue
        with open(bj, encoding='utf-8') as fh:
            tv = analyzeBitstream([int(x, 16) for x in _json.load(fh)['bitstream']])['3V3']
        with open(sj, encoding='utf-8') as fh:
            r = placeAndRoute(_json.load(fh))
        to = analyze(r['pk'], r['nl'])['3V3']
        rv.append(tv['mhz'] / vend['mhz'])
        ro.append(to['mhz'] / vend['mhz'])
        log(f"{d.ljust(26)} {num_str(vend['mhz']).rjust(5)} MHz | {to_fixed(tv['mhz'], 1).rjust(5)} MHz ({tv['levels']} lv) | "
            f"{to_fixed(to['mhz'], 1).rjust(5)} MHz ({to['levels']} lv)")
    sv, ov = _stats(rv), _stats(ro)
    log(f'\nmodel on the vendor bitstream / vendor report: {sv[0]}   (checks the model and the path analysis)')
    log(f'model on our placement / vendor report:        {ov[0]}   (> 1: our placement is shallower)')
    return {'vendor_bitstream': sv[1], 'our_placement': ov[1]}


# The speed-test results (PIC16F13145, worst case of the two PIC16 chips): fastest passing / first failing clock in MHz
# for the flip-flops behind 5 and 8 LUT levels, per voltage. A mostly-correct clock (< 10 % of cycles wrong) counts as
# "at the edge": either prediction is accepted there.
OBS = {   # v: {5: [pass, fail, edge?], 8: [...]}
    '3V3': {5: [16, 32], 8: [8, 16]}, '3V0': {5: [16, 32], 8: [8, 16]}, '2V7': {5: [8, 16], 8: [8, 16]},
    '2V5': {5: [8, 16], 8: [4, 8, 'edge']}, '2V2': {5: [8, 16], 8: [4, 8]}, '2V0': {5: [4, 8, 'edge'], 8: [4, 8]},
    '1V8': {5: [4, 8], 8: [2, 4, 'edge']},
}


def measured_check(log=print):
    """timing16.js --measured-check. Returns (ok_count, total)."""
    bad = total = 0
    log('volt  levels  per-level  predicted max   measured pass / fail   verdict')
    for v in MVOLTS:
        for n in (5, 8):
            total += 1
            pred = 1000 / (n * MEASURED[v])
            o = OBS[v][n]
            p, f, edge = o[0], o[1], (o[2] if len(o) > 2 else None)
            ok = (pred >= p and (pred < f or bool(edge and pred <= f * 1.05))) or bool(edge and abs(pred - f) / f < 0.1)
            if not ok:
                bad += 1
            log(f"{v}  {n}       {to_fixed(MEASURED[v], 1).rjust(5)} ns  {to_fixed(pred, 1).rjust(6)} MHz     "
                f"{str(p).rjust(3)} / {str(f).ljust(3)}{' (edge)' if edge else '       '}   {'ok' if ok else 'MISMATCH'}")
    log(f'{bad} mismatches' if bad else 'the measured model reproduces every pass/fail of the speed test')
    return total - bad, total
