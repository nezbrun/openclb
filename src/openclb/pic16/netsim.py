"""Golden reference for the PIC16F131xx / PIC16F132xx (port of clb-re/frontend16/netsim16.js): load the logical
netlist (Yosys JSON from the CLB Synthesizer, or ours) and simulate it cycle by cycle with the same timing model as
sim.py, so the two compare output for output."""
import re

from . import arch as A
from ..util import ClbError
from ._js import js_keys, js_str


def portOfBit(mod, bit):
    for p in js_keys(mod['ports']):
        if _includes(mod['ports'][p]['bits'], bit):
            return p
    raise ClbError(f'no port for bit {js_str(bit)}')


def _includes(arr, x):
    """Array.prototype.includes (SameValueZero: 1 and '1' differ, True is not 1)"""
    for y in arr:
        if type(y) is type(x) and y == x:
            return True
        if isinstance(y, (int, float)) and isinstance(x, (int, float)) and not isinstance(y, bool) \
                and not isinstance(x, bool) and y == x:
            return True
    return False


# PIC16F132xx peripheral signals the CLB Synthesizer offers as output ports (editor list, probe round 4), each carried
# on one of the trigger lines CLB_BLE_OUT_TRIG[0..3]; the order is the line allocation order.
PERIPH_TRIG = ['TMR0CLK', 'TMR1CLK', 'TMR1GATE', 'TMR2CLK', 'TMR2RST', 'TMR3CLK', 'TMR3GATE', 'TMR4CLK', 'TMR4RST',
               'CCP1CAP', 'CCP2CAP', 'ADCTRIG']

# PIC16F131xx CLB Synthesizer ports that feed a peripheral from a fixed BLE (Microchip's examples)
PERIPH_BLE = {
    'CLB_TMR0_IN': {'sites': [31], 'firmware': lambda b: 'T0CON1.T0CS = 6 (CLB_BLE[31])'},
    'CLB_TMR1_IN': {'sites': [0, 1, 2, 3], 'firmware': lambda b: f'T1CLK = {18 + b} (CLB_BLE[{b}])'},
}

_RE_MODE = re.compile(r'(.*)_(sync|async|posedge|negedge)', re.ASCII)
_RE_SWIN = re.compile(r'CLBSWIN(\d+)', re.ASCII)
_RE_PPS = re.compile(r'PPS_OUT([0-7])')
_RE_IRQ = re.compile(r'CLB_IRQ([0-3])')
_RE_OE = re.compile(r'PPS_OE([0-7])')
_RE_SWOUT = re.compile(r'CLBSWOUT(1[0-5]|[0-9])')
_RE_SWOUT_LH = re.compile(r'CLBSWOUT([LH])([0-7])')
_RE_TRISC = re.compile(r'TRISC([0-7])')
_RE_TRIG = re.compile(r'CLB_(?:BLE_OUT_)?TRIG([0-3])')
_RE_LUT = re.compile(r'LUT[1-4]')


def _net(b):
    if isinstance(b, int) and not isinstance(b, bool):
        return f'n{b}'
    if isinstance(b, float):
        return f'n{js_str(b)}'
    return b if b == '0' or b == '1' else 'x'


def _ble_attr(mod, port):
    """The (* clb_ble = ... *) attribute of an output port: a BLE number, or None for absent / "auto".
    Yosys writes an integer attribute as 32 binary digits, and a string as itself (with a trailing space added when
    it would otherwise look binary), so (* clb_ble = 7 *), (* clb_ble = "7" *) and (* clb_ble = "auto" *) all work."""
    nn = (mod.get('netnames') or {}).get(port) or {}
    a = (nn.get('attributes') or {}).get('clb_ble')
    if a is None:
        return None
    s = str(a)
    if not s.endswith(' ') and re.fullmatch(r'[01]{32}', s):
        v = int(s, 2)
    else:
        s = s.strip()
        if s.lower() in ('', 'auto'):
            return None
        if not s.isdigit():
            raise ClbError(f'{port}: (* clb_ble = "{s}" *): give a BLE number 0..{A.NBLE - 1}, or "auto" to let the '
                           f'placer choose')
        v = int(s)
    if not 0 <= v < A.NBLE:
        raise ClbError(f'{port}: (* clb_ble = {v} *): there are BLEs 0..{A.NBLE - 1} only')
    return v


def loadNetlist16(json, top='main', device='pic16f131xx'):
    """device: 'pic16f131xx' (default) or 'pic16f132xx' (6-bit input sources, see arch.SOURCES_132)"""
    top = top or 'main'
    device = device or 'pic16f131xx'
    SRC = A.sources_for(device)
    mod = json['modules'].get(top)
    if not mod:
        raise ClbError(f'module {top} not found')
    net = _net
    inputs, outputs, luts, ffs, counters = [], [], [], [], []
    cells = mod['cells']
    for name in js_keys(cells):
        c = cells[name]
        k = c.get('connections', {})
        ctype = c['type']
        if ctype.startswith('$spec'):
            continue                                               # timing annotations
        if ctype == 'IB':
            port = portOfBit(mod, k['P'][0])
            if port == 'CLK':
                continue
            m = _RE_MODE.fullmatch(port)
            if not m:
                raise ClbError(f'input port without mode suffix: {port}')
            sw = _RE_SWIN.fullmatch(m[1])
            if sw:
                if int(sw[1]) > 31:
                    raise ClbError(f'no such software input: {port}')
                if m[2] != 'sync':
                    raise ClbError(f'software input {port}: only _sync is possible (CLBSWIN has no synchronizer)')
                inputs.append({'net': net(k['O'][0]), 'port': port, 'key': A.swin_key(int(sw[1])), 'swin': int(sw[1]),
                               'mode': 'direct'})
            else:
                if m[1] not in SRC:
                    raise ClbError(f"unknown input source for {device}: {m[1]} (add it to arch16.js "
                                     f"SOURCES{'_132' if device == 'pic16f132xx' else ''})")
                inputs.append({'net': net(k['O'][0]), 'port': port, 'key': SRC[m[1]], 'src': SRC[m[1]], 'mode': m[2],
                               'zero': m[1] == 'ZERO'})
        elif ctype == 'OB':
            port = portOfBit(mod, k['P'][0])
            target = None
            m = None
            if (m := _RE_PPS.fullmatch(port)):
                target = {'kind': 'pin', 'index': int(m[1])}
            elif (m := _RE_IRQ.fullmatch(port)):
                target = {'kind': 'irq', 'index': int(m[1])}
            # output enable of PPS_OUTn (1 = drive). PIC16F131xx: placed on one of BLE 3, 7, ... 31; firmware selects it
            # with CLB16_SetOutputEnable(n, CLB16_OE_BLE(b)) (written to clb_output_mappings.h). TRIS is then ignored.
            # PIC16F132xx: CLBPPS_OEn, selected in the bitstream header; the pin's TRISxyPPS = 1 + n.
            elif (m := _RE_OE.fullmatch(port)):
                target = {'kind': 'oe', 'index': int(m[1])}
            # PIC16F132xx software output k (read by firmware in CLBSWOUTH:L), selected in the bitstream header.
            # CLBSWOUT<k> (k = 0..15) is our name. The vendor's (round 4, 2026-11-25) are CLBSWOUTL0..7 = fields 0..7
            # and CLBSWOUTH0..3 = fields 8..11; high bits 4..7 (fields 12..15) are the trigger lines CLB_BLE_OUT_TRIG0..3.
            elif (m := _RE_SWOUT.fullmatch(port)) or (m := _RE_SWOUT_LH.fullmatch(port)):
                if device != 'pic16f132xx':
                    raise ClbError(f'{port}: software outputs exist only on the PIC16F132xx')
                g2 = m[2] if m.re.groups >= 2 else None
                if g2 is None:
                    target = {'kind': 'swout', 'index': int(m[1])}
                elif m[1] == 'L':
                    target = {'kind': 'swout', 'index': int(g2)}
                elif int(g2) < 4:
                    target = {'kind': 'swout', 'index': 8 + int(g2)}
                else:
                    raise ClbError(f'{port}: CLBSWOUTH bits 4-7 are the trigger lines; use CLB_BLE_OUT_TRIG'
                                     f'{int(g2) - 4} (or CLBSWOUT{8 + int(g2)})')
            # PIC16F132xx vendor port names (Microchip's examples): TRISC<n> = CLBPPS_OE[n] (same as PPS_OE<n>).
            elif (m := _RE_TRISC.fullmatch(port)):
                if device != 'pic16f132xx':
                    raise ClbError(f'{port}: vendor alias of PPS_OE{m[1]} on the PIC16F132xx; use PPS_OE{m[1]}')
                target = {'kind': 'oe', 'index': int(m[1])}
            # PIC16F132xx peripheral trigger lines CLB_BLE_OUT_TRIG[0..3] = header fields 12..15 (the same signals as
            # CLBSWOUT12..15). CLB_TRIG<k> (ours) and CLB_BLE_OUT_TRIG<k> (vendor) fix line k; the vendor's peripheral
            # signals (editor list, round 4) get a line below.
            elif (m := _RE_TRIG.fullmatch(port)):
                if device != 'pic16f132xx':
                    raise ClbError(f'{port}: trigger lines exist only on the PIC16F132xx')
                target = {'kind': 'swout', 'index': 12 + int(m[1]), 'trig': int(m[1])}
            elif port in PERIPH_TRIG:
                if device != 'pic16f132xx':
                    raise ClbError(f'{port}: CLB trigger lines exist only on the PIC16F132xx')
                # line assigned after all ports are known
                target = {'kind': 'swout', 'index': -1, 'periph': PERIPH_TRIG.index(port)}
            # PIC16F131xx peripheral inputs: the peripheral reads one BLE output directly (datasheet CLB_BLE[n] = BLE n).
            # Timer0 T0CS = 6 is BLE 31 only; Timer1 T1CLK 18..21 = BLE 0..3 (the vendor picks one: BLE 1 in the
            # tachometer and quadrature examples, BLE 0 in ws2812-matrix; MCC's T1CLK follows). The placer picks; index
            # is set after placement.
            elif device != 'pic16f132xx' and port in PERIPH_BLE:
                p = PERIPH_BLE[port]
                target = {'kind': 'ble', 'index': p['sites'][0] if len(p['sites']) == 1 else None, 'sites': p['sites'],
                          'bleOf': port, 'firmware': p['firmware']}
            if not target:
                raise ClbError(f'unsupported output port: {port}')
            outputs.append({'net': net(k['I'][0]), 'port': port, 'target': target})
        elif _RE_LUT.fullmatch(ctype):
            n, s = int(ctype[3]), c['parameters']['INIT']
            tt = []
            for i in range(1 << n):
                j = len(s) - 1 - i
                tt.append(1 if j >= 0 and s[j] == '1' else 0)
            luts.append({'name': name, 'inputs': [net(k[f'I{i}'][0]) for i in range(n)], 'tt': tt, 'out': net(k['O'][0])})
        elif ctype == 'DFF':
            init = (c.get('parameters') or {}).get('INIT')
            if init and '1' in str(init):
                raise ClbError(f'DFF {name} with INIT=1 is not supported')
            ffs.append({'name': name, 'd': net(k['D'][0]), 'q': net(k['Q'][0])})
        elif ctype == 'CLB_COUNTER':
            def pin(p, k=k):
                return net(k[p][0]) if k.get(p) else None
            counters.append({'name': name, 'stop': pin('STOP') or '0', 'reset': pin('RESET') or '0',
                             'is': [pin(f'COUNT_IS_{i}') for i in range(8)]})
        else:
            raise ClbError(f'unsupported cell type {ctype} ({name})')
    if len(counters) > 1:
        raise ClbError(f'{len(counters)} CLB_COUNTERs: the PIC16F131xx CLB has one')
    # Peripheral signal ports -> trigger lines, as the vendor's synthesizer does (4 examples, T01, T03): Timer0 can only
    # take CLB_BLE_OUT_TRIG[0] (T0CS = 6), so TMR0CLK gets line 0; the others get the lowest free line, in PERIPH_TRIG
    # order (T03: TMR2RST -> 0, TMR3CLK -> 1).
    used = set(o['target']['index'] - 12 for o in outputs if o['target']['kind'] == 'swout' and o['target']['index'] >= 12)
    for o in sorted((o for o in outputs if 'periph' in o['target']), key=lambda o: o['target']['periph']):
        t0 = o['port'] == 'TMR0CLK'
        line = 0 if t0 else next((l for l in (0, 1, 2, 3) if l not in used), None)
        if line is None or line in used:
            raise ClbError(f"{o['port']}: no free trigger line"
                             f"{' (Timer0 can only use CLB_BLE_OUT_TRIG[0], already taken)' if t0 else ''}")
        used.add(line)
        o['target'] = {'kind': 'swout', 'index': 12 + line, 'trig': line}
    for o in outputs:
        t = o['target']
        if t['kind'] == 'swout' and t['index'] >= 12 and 'trig' not in t:
            t['trig'] = t['index'] - 12
    # (* clb_ble = N *) on an output port: the BLE that drives it must be BLE N (checked against the output's allowed
    # BLEs in pnr.sitesOf). Absent or "auto": the placer chooses, as before. Two outputs fixed to the same BLE must be
    # the same signal.
    fixedBy = {}
    for o in outputs:
        f = _ble_attr(mod, o['port'])
        if f is None:
            continue
        o['target']['ble_fix'] = f
        o['target']['port'] = o['port']
        prev = fixedBy.get(f)
        if prev and prev['net'] != o['net']:
            raise ClbError(f"{prev['port']} and {o['port']}: both fixed to BLE {f} (* clb_ble *), but they are "
                           f"different signals")
        fixedBy[f] = o
    # one source per output/header field (e.g. TRISC0 and PPS_OE0, or CLBSWOUT12 and TMR0CLK, name the same field)
    byTarget = {}
    for o in outputs:
        key = f"{o['target']['kind']}{js_str(o['target']['index'])}"
        other = byTarget.get(key)
        if other:
            raise ClbError(f"{other['port']} and {o['port']} drive the same output ({key})")
        byTarget[key] = o
    # readable names: net -> Verilog signal name (e.g. "U1.q[11]"), from the netnames Yosys did not hide
    netNames = {}
    nn = mod.get('netnames') or {}
    for nm in js_keys(nn):
        v = nn[nm]
        if v.get('hide_name'):
            continue
        bits = v['bits']
        for i, b in enumerate(bits):
            n = net(b)
            if n not in netNames:
                netNames[n] = f'{nm}[{i}]' if len(bits) > 1 else nm
    return {'inputs': inputs, 'outputs': outputs, 'luts': luts, 'ffs': ffs, 'counters': counters, 'netNames': netNames,
            'device': device}


load_netlist16 = loadNetlist16


class _NetSim:
    __slots__ = ('step',)

    def __init__(self, step):
        self.step = step


def createNetSim(nl):
    """Netlist simulator: .step(raw) -> {'pin', 'irq', 'oe', 'swout', 'ble', 'count'}"""
    val = {'0': 0, '1': 1, 'x': 0}
    ffq = {}
    for f in nl['ffs']:
        ffq[f['q']] = 0
    stage1, sync, prev = {}, {}, {}   # two-stage synchronizer, as in sim.py
    edge1, edge2 = {}, {}             # edge suppression, as in sim.py
    cnt = nl['counters'][0] if nl['counters'] else None
    st = {'count': 0}
    inputs, luts, outputs, ffs = nl['inputs'], nl['luts'], nl['outputs'], nl['ffs']
    lut_rows = [(l['inputs'], l['tt'], l['out']) for l in luts]

    def step(raw):
        count = st['count']
        for i in inputs:
            port = i['port']
            now = 1 if (not i.get('zero') and raw(i['key'])) else 0
            s, p, e2 = sync.get(port, 0) or 0, prev.get(port, 0) or 0, edge2.get(port, 0) or 0
            mode = i['mode']
            val[i['net']] = (now if mode == 'direct' or mode == 'async' else s if mode == 'sync'
                             else (s & ~p & ~e2 & 1) if mode == 'posedge' else (~s & p & ~e2 & 1))
        if cnt:
            for idx, n in enumerate(cnt['is']):
                if n:
                    val[n] = 1 if count == idx else 0
        for q, v in ffq.items():
            val[q] = v
        changed = True
        it = 0
        while changed and it < 256:
            changed = False
            for ins, tt, out in lut_rows:
                x = 0
                for k, n in enumerate(ins):
                    x |= (val.get(n) or 0) << k
                if val.get(out) != tt[x]:
                    val[out] = tt[x]
                    changed = True
            it += 1
        res = {'pin': [0] * A.NOUT, 'irq': [0] * A.NIRQ, 'oe': [0] * A.NOUT, 'swout': [0] * 16, 'ble': [0] * A.NBLE}
        for o in outputs:
            t = o['target']
            arr, idx = res[t['kind']], t['index']
            if isinstance(idx, int) and 0 <= idx < len(arr):
                arr[idx] = val.get(o['net']) or 0
            elif isinstance(idx, int) and idx >= len(arr):   # JS grows the array
                arr.extend([None] * (idx - len(arr)))
                arr.append(val.get(o['net']) or 0)
        # clock edge (counter model: see sim.py)
        if cnt:
            if val.get(cnt['reset']):
                count = 0
            elif not val.get(cnt['stop']):
                count = (count + 1) & 7
        for f in ffs:
            ffq[f['q']] = val.get(f['d']) or 0
        for i in inputs:
            if i['mode'] != 'direct':
                port = i['port']
                edge2[port] = edge1.get(port, 0) or 0
                edge1[port] = (val.get(i['net']) or 0) if i['mode'] == 'posedge' or i['mode'] == 'negedge' else 0
                prev[port] = sync.get(port, 0) or 0
                sync[port] = stage1.get(port, 0) or 0
                stage1[port] = 1 if (not i.get('zero') and raw(i['key'])) else 0
        res['count'] = count
        st['count'] = count
        return res

    return _NetSim(step)
