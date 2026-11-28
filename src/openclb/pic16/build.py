"""PIC16F131xx / PIC16F132xx offline back end driver (port of clb-re/frontend16/run16.js, without its command line):

  build(json, opts=None, device=, top=, seed=, clkdiv=)  Yosys netlist -> placement, FASM, bitstream words
  self_check(r, cycles, seed)                  our bitstream vs the netlist it came from (None = same behaviour)
  write_outputs(r, out_dir, name, sym)         out.fasm, bitstream.json, bitstream.S, clb_output_mappings.h
  bitstream_s, output_mappings, used_bles, timing_text
  selftest(samples_dir)                        run16.js --selftest
"""
import json as _json
import os
import re
import time

from .pnr import placeAndRoute
from ..util import ClbError
from ..autoload import s_lines as autoload_end
from .assemble import assemble
from .sim import createSim, compareSims, decode
from .netsim import createNetSim
from ._js import to_fixed, num_str


def build(json, opts=None, device=None, top=None, seed=None, clkdiv=None):
    """run16.js build(json, opts). Options as keywords or an opts dict (as openclb.q35.build):
      device: 'pic16f131xx' (PIC16F13145 ..., 102 words; default) or 'pic16f132xx' (PIC16F13256/76, 108 words)
      top ('main'), seed (1), clkdiv (default: the (* syscfg.clkdiv.DIV<n> *) attribute, else 1)
    Returns the placeAndRoute dict ('nl', 'pk', 'pl', 'fasm', 'attempt', 'repairs', 'clkdiv', 'oe', 'trig',
    'periph', 'device') plus 'words'."""
    r = placeAndRoute(json, opts, device=device, top=top, seed=seed, clkdiv=clkdiv)
    a = assemble(r['fasm'], r['device'])
    if a['unhandled']:
        raise ClbError('assembler did not understand:\n  ' + '\n  '.join(a['unhandled']))
    return {**r, 'words': a['words']}


def _unique(xs):
    return list(dict.fromkeys(xs))


class _OeNet:
    """selfCheck's wrapper: an output enable is compared as the output of the BLE it was placed on"""
    __slots__ = ('ns', 'oe')

    def __init__(self, ns, oe):
        self.ns, self.oe = ns, oe

    def step(self, raw):
        o = self.ns.step(raw)
        # keep the netlist's own BLE outputs (CLB_TMR0_IN / CLB_TMR1_IN are read by the peripheral straight from a BLE)
        ble = dict(enumerate(o.get('ble') or []))
        for m in self.oe:
            oe_arr = o['oe']
            ble[m['ble']] = oe_arr[m['out']] if 0 <= m['out'] < len(oe_arr) else None
        o['ble'] = ble
        return o


def self_check(r, cycles=5000, seed=4242):
    """Our bitstream vs the netlist it came from: None (0 errors and identical outputs), or a description of the failure.
    PIC16F131xx: an output enable PPS_OEn is checked as the output of the BLE it was placed on (the firmware selects
    that BLE). PIC16F132xx: PPS_OEn and CLBSWOUTk are in the bitstream header, so they are compared directly."""
    bs, ns = createSim(r['words']), createNetSim(r['nl'])
    p132 = r['device'] == 'pic16f132xx'
    oe = [] if p132 else (r.get('oe') or [])
    net = _OeNet(ns, oe)
    targets = [o['target'] for o in r['nl']['outputs'] if p132 or o['target']['kind'] != 'oe'] + \
              [{'kind': 'ble', 'index': m['ble']} for m in oe]
    c = compareSims(bs, net, targets, _unique(i['key'] for i in r['nl']['inputs']), cycles, seed)
    if not c['ok']:
        return (f"mismatch at cycle {c['cycle']} on {c['output']['kind']}{_s(c['output']['index'])}: "
                f"bitstream={_s(c['a'])} netlist={_s(c['b'])}")
    if len(bs.errors):
        return 'bitstream sim: ' + '; '.join(bs.errors)
    return None


def _s(v):
    if v is None:
        return 'undefined'
    return num_str(v) if isinstance(v, (int, float)) else str(v)


def _hex4(v):
    return format(v, '04X')


def bitstream_s(words, name, sym=None, device='pic16f131xx', autoload=None):
    """sym: label stem (default clb_config -> _start_clb_config / _end_clb_config, as MCC uses).
    PIC16 program memory: 14-bit words, so delta=2 and class STRCODE (as in MCC's clbBitstream.s).
    autoload: word address for the automatic configuration at start-up (PIC16F132xx only; CLBSU = ON, CLBSA =
    address >> 8): an absolute psect at that address (openclb build --autoload). None (default): relocatable."""
    sym = sym or 'clb_config'
    device = device or 'pic16f131xx'
    fam = 'PIC16F132xx (PIC16F13256/76), 108' if device == 'pic16f132xx' else 'PIC16F131xx, 102'
    return (f'/* CLB bitstream for the {fam} words, generated offline by clb-re/frontend16 (design: {name}) */\n'
            f'GLOBAL  _start_{sym}\n'
            f'GLOBAL  _end_{sym}\n'
            + (f'PSECT  {sym},global,class=STRCODE,delta=2,noexec,split=0,merge=0,keep\n' if autoload is None else
               f'PSECT  {sym},global,class=STRCODE,delta=2,abs,ovrld,noexec,keep\nORG  0x{autoload:X}\n')
            + f'_start_{sym}:\n'
            + '\n'.join('    DW  0x' + _hex4(v) for v in words) + '\n'
            f'_end_{sym}:\n'
            + (autoload_end() if autoload is not None else ''))


def trigger_firmware(port, k):
    """The peripheral-side selection for a vendor trigger port on line k (codes from the DS40002664C tables; only the
    timer clocks and the Timer1 gate are tested on the board, test 6)."""
    if port == 'TMR0CLK':
        return 'T0CON1.CS = 6 (Timer0 takes only line 0)'
    m = re.fullmatch(r'TMR([13])CLK', port)
    if m:
        return f'T{m[1]}CLK = {18 + k}'
    m = re.fullmatch(r'TMR([13])GATE', port)
    if m:
        return f'T{m[1]}GATE = {27 + k} (gate source select)'
    m = re.fullmatch(r'TMR([24])CLK', port)
    if m:
        return f'T{m[1]}CLKCON = {16 + k}'
    m = re.fullmatch(r'TMR([24])RST', port)
    if m:
        return f'T{m[1]}RST = {21 + k} (external reset source)'
    m = re.fullmatch(r'CCP([12])CAP', port)
    if m:
        return f'CCP{m[1]}CAP = {8 + k} (capture trigger source)'
    if port == 'ADCTRIG':
        return f'ADACT = {34 + k} (auto-conversion trigger)'
    return None


def output_mappings(r, name):
    """clb_output_mappings.h: where each output enable PPS_OEn was placed, and the firmware line that selects it.
    Always written (empty of defines when the design has no PPS_OEn), so firmware can include it unconditionally."""
    p132 = r['device'] == 'pic16f132xx'
    lines = []
    for m in r.get('oe') or []:
        how = 'fixed by (* clb_ble *) at' if m.get('fixed') else 'placed on'
        if p132:
            lines.append(f"// {m['port']}: CLBPPS_OE[{m['out']}] from BLE {m['ble']} (row {m['ble'] >> 2}, in the bitstream"
                         f"{'; fixed by (* clb_ble *)' if m.get('fixed') else ''})\n"
                         f"//   firmware: TRISxyPPS = CLB16_PPS_OE({m['out']}) (= {m['out'] + 1}, measured; the pin's TRISxy stays 1)\n"
                         f"#define CLB_PPS_OE{m['out']}_BLE {m['ble']}")
        else:
            lines.append(f"// {m['port']}: output enable of CLBPPSOUT{m['out']} {how} BLE {m['ble']}\n"
                         f"//   firmware: CLB16_SetOutputEnable({m['out']}, CLB16_OE_BLE({m['ble']}));   (the pin then drives when the BLE is 1; TRIS is ignored)\n"
                         f"#define CLB_PPS_OE{m['out']}_BLE {m['ble']}")
    # PIC16F131xx peripheral inputs read straight from a BLE (CLB_TMR0_IN, CLB_TMR1_IN)
    for p in r.get('periph') or []:
        lines.append(f"// {p['port']}: read by the peripheral from BLE {p['ble']}\n//   firmware: {p['firmware']}\n"
                     f"#define {p['port']}_BLE {p['ble']}")
    # trigger lines CLB_BLE_OUT_TRIG[k] into the other peripherals (selection codes from the DS40002664C tables)
    for t in r.get('trig') or []:
        k = t['line']
        fw = trigger_firmware(t['port'], k)
        lines.append(f"// {t['port']}: CLB_BLE_OUT_TRIG[{k}] (header field {12 + k}, also CLBSWOUT{12 + k}) from BLE {t['ble']}\n"
                     + (f'//   firmware: {fw}\n' if fw else '')
                     + f"//   selects: {'T0CS 6, ' if k == 0 else ''}T1/3CLK {18 + k}, T1/3 gate GSS {27 + k}, T2/4 CLKCON {16 + k}, T2/4 RSEL {21 + k},\n"
                     f'//            CCP CTS {8 + k}, ADC ACT {34 + k}\n'
                     f"#define {t['port'] if t['port'].startswith('CLB_') else 'CLB_' + t['port']}_TRIG {k}")
    return (f'/* CLB output mappings, generated offline by clb-re/frontend16 (design: {name}).\n'
            + ('   PIC16F132xx: PPS_OEn and CLBSWOUTk sources are in the bitstream; the pin picks CLBPPS_OE[n] through its TRISxyPPS,\n'
               '   firmware reads CLBSWOUTk as bit k of CLB16_SwoutRead().\n' if p132
               else '   PPS_OEn output enables are not part of the bitstream: firmware selects their BLE with CLB16_SetOutputEnable.\n')
            + ('   Trigger ports (CLB_TRIGk, CLB_BLE_OUT_TRIGk, TMRxCLK/GATE/RST, CCPxCAP, ADCTRIG, CLBSWOUT12..15) get\n'
               '   CLB_<port>_TRIG = their CLB_BLE_OUT_TRIG line.\n' if p132 else '')
            + '   If the design has no such ports, this file defines nothing. */\n#ifndef CLB_OUTPUT_MAPPINGS_H\n#define CLB_OUTPUT_MAPPINGS_H\n'
            + ('\n'.join(lines) + '\n' if lines else '') + '#endif\n')


def bitstream_json_text(words, device):
    return _json.dumps({'clb': device, 'bitstream': ['0x' + _hex4(v) for v in words]}, separators=(',', ':'))


def write_outputs(r, out_dir, name, sym=None, fmt='S', autoload=None):
    """fmt 'S' (default, as the JS): bitstream.S; 'c': bitstream.c instead (the words as the body of a function, see
    csource.py), and clb_output_mappings.h then also declares start_<sym> / end_<sym>"""
    os.makedirs(out_dir, exist_ok=True)

    def w(fn, text):
        with open(os.path.join(out_dir, fn), 'w', encoding='utf-8', newline='') as fh:
            fh.write(text)

    w('out.fasm', r['fasm'])
    w('bitstream.json', bitstream_json_text(r['words'], r['device']))
    s_text = bitstream_s(r['words'], name, sym, r['device'], autoload)
    h_text = output_mappings(r, name)
    if fmt == 'c':
        from ..csource import from_asm, add_decl
        w('bitstream.c', from_asm(s_text, 'pic16', sym))
        h_text = add_decl(h_text, 'pic16', sym, len(r['words']))
    else:
        w('bitstream.S', s_text)
    w('clb_output_mappings.h', h_text)


def used_bles(words):
    return sum(1 for b in decode(words)['bles'] if b['lut'])


def timing_text(r, fclb_mhz=None):
    """Timing estimate (timing.py) as text; with fclb_mhz (the CLB clock source before the divider) also a warning if
    the resulting CLB clock is above the 3.3 V estimate."""
    from .timing import analyze, analyzeMeasured, report
    t, tm = analyze(r['pk'], r['nl']), analyzeMeasured(r['pk'], r['nl'])
    s = report(t, tm)
    if fclb_mhz:
        f = fclb_mhz / r['clkdiv']
        mx, meas = t['3V3']['mhz'], tm['3V3']['mhz']
        s += (f"\n  CLB clock {num_str(fclb_mhz)} MHz / {r['clkdiv']} = {num_str(float(to_fixed(f, 3)))} MHz: "
              + (f'within the conservative 3V3 estimate ({to_fixed(mx, 1)} MHz)' if f <= mx
                 else f'above the conservative 3V3 estimate ({to_fixed(mx, 1)} MHz) but within measured typical silicon '
                      f'({to_fixed(meas, 1)} MHz at 3V3, room temperature): no margin for temperature or other parts'
                 if f <= meas
                 else f'WARNING: above both the conservative 3V3 estimate ({to_fixed(mx, 1)} MHz) and measured typical silicon '
                      f'({to_fixed(meas, 1)} MHz): expect failures; raise --clkdiv'))
    return s


def _read_json(p):
    with open(p, encoding='utf-8') as fh:
        return _json.load(fh)


def selftest(samples_dir, log=print):
    """run16.js --selftest: for every vendor sample, place its build/synth.json, assemble, then simulate our bitstream
    against (a) the netlist and (b) the vendor bitstream under the same stimulus. Returns (passed, total)."""
    passed = total = 0
    for d in sorted(os.listdir(samples_dir)):
        sj = os.path.join(samples_dir, d, 'build', 'synth.json')
        bj = os.path.join(samples_dir, d, 'build', 'bitstream.json')
        if not os.path.exists(sj) or not os.path.exists(bj):
            continue
        total += 1
        t0 = time.time()
        try:
            vj = _read_json(bj)
            r = build(_read_json(sj), device=vj.get('clb'))
            vendor = [int(x, 16) for x in vj['bitstream']]
            errs = []
            e1 = self_check(r, 3000, 12345)
            if e1:
                errs.append('vs netlist: ' + e1)
            vs, os_ = createSim(vendor), createSim(r['words'])
            c = compareSims(os_, vs, [o['target'] for o in r['nl']['outputs']],
                            _unique(i['key'] for i in r['nl']['inputs']), 3000, 777)
            if not c['ok']:
                errs.append(f"vs vendor: mismatch at cycle {c['cycle']} on {c['output']['kind']}{_s(c['output']['index'])}: "
                            f"ours={_s(c['a'])} vendor={_s(c['b'])}")
            if not errs:
                passed += 1
            log(f"{'FAIL' if errs else 'PASS'} {d.ljust(28)} BLEs={str(len(r['pk']['bles'])).rjust(2)} "
                f"(vendor {str(used_bles(vendor)).rjust(2)}) attempts={r['attempt'] + 1} repairs={r['repairs']} "
                f"{int((time.time() - t0) * 1000)}ms{'  ' + ' | '.join(errs) if errs else ''}")
        except Exception as e:  # noqa: BLE001 (reported per design, as the JS does)
            log(f'FAIL {d.ljust(28)} {str(e).split(chr(10))[0]}')
    log(f'\n{passed}/{total} designs: our placement behaves like the netlist and like the vendor bitstream.')
    return passed, total


def read_verilog_dir(dirname):
    """{file name: text} of the .v / .sv files in a directory (synth16.mjs readV)"""
    f = {}
    for n in os.listdir(dirname):
        if re.search(r'\.s?v$', n):
            with open(os.path.join(dirname, n), encoding='utf-8', newline='') as fh:
                f[n] = fh.read()
    return f


def synth_selftest(samples_dir, log=print):
    """synth16.mjs --selftest: re-synthesize every PIC16 vendor sample from its input/*.v (openclb.yosys) and compare
    our bitstream with the vendor bitstream (and with our netlist) in simulation. Returns (passed, total)."""
    from ..yosys import synthesize
    passed = total = 0
    for d in sorted(os.listdir(samples_dir)):
        inDir = os.path.join(samples_dir, d, 'input')
        bj = os.path.join(samples_dir, d, 'build', 'bitstream.json')
        if not os.path.exists(bj) or not os.path.exists(os.path.join(inDir, 'main.v')):
            continue
        total += 1
        try:
            t0 = time.time()
            json, _log = synthesize(read_verilog_dir(inDir))
            t1 = time.time()
            vj = _read_json(bj)
            r = build(json, device=vj.get('clb'))
            vendor = [int(x, 16) for x in vj['bitstream']]
            errs = []
            e1 = self_check(r, 3000, 12345)
            if e1:
                errs.append('vs our netlist: ' + e1)
            c = compareSims(createSim(r['words']), createSim(vendor), [o['target'] for o in r['nl']['outputs']],
                            _unique(i['key'] for i in r['nl']['inputs']), 3000, 777)
            if not c['ok']:
                errs.append(f"vs vendor: mismatch at cycle {c['cycle']} on {c['output']['kind']}{_s(c['output']['index'])}: "
                            f"ours={_s(c['a'])} vendor={_s(c['b'])}")
            vdiv = decode(vendor)['clkdiv']
            if vdiv != r['clkdiv']:
                errs.append(f"clock divider /{r['clkdiv']}, vendor /{vdiv}")
            if not errs:
                passed += 1
            log(f"{'FAIL' if errs else 'PASS'} {d.ljust(28)} BLEs={str(len(r['pk']['bles'])).rjust(2)} "
                f"(vendor {str(used_bles(vendor)).rjust(2)}) repairs={r['repairs']} yosys {int((t1 - t0) * 1000)}ms "
                f"place {int((time.time() - t1) * 1000)}ms{'  ' + ' | '.join(errs) if errs else ''}")
        except Exception as e:  # noqa: BLE001
            log(f'FAIL {d.ljust(28)} {str(e).split(chr(10))[0]}')
    log(f'\n{passed}/{total} designs: Verilog -> offline PIC16 bitstream behaves like the vendor bitstream.')
    return passed, total
