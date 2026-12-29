"""openclb command line.

  openclb build <design.v ...|design.clb|dir> --device PIC18F56Q35 [-o OUTDIR] [--top main] [--symbol clb_config]
                [--seed N] [--clkdiv N] [--fclb MHz] [--keep] [--format c|S] [--autoload ADDR]
  openclb drivers --device PIC16F13145 [-o OUTDIR]
  openclb devices
  openclb selftest
  openclb --version
"""
import argparse
import os
import re
import shutil
import sys
import tempfile

from . import __version__
from .devices import DEVICES, lookup
from .util import ClbError

FAMILIES = {
    'q35': 'PIC18-Q35: 418-word bitstream',
    'pic16f131xx': 'PIC16F131xx: 102-word bitstream',
    'pic16f132xx': 'PIC16F132xx: 108-word bitstream',
}
DRIVERS = {'q35': ('q35', ['clb_loader.c', 'clb_loader.h']),
           'pic16f131xx': ('pic16', ['clb16.c', 'clb16.h']),
           'pic16f132xx': ('pic16', ['clb16.c', 'clb16.h'])}


def family_of(device):
    """Device or family name (any case, as MPLAB names it: PIC18F56Q35, 18F56Q35, PIC16F13145, pic16f132xx...)"""
    part = lookup(device)
    if part:
        return part.family
    d = (device or '').strip().upper()
    if d.startswith('PIC'):
        d = d[3:]
    if d in ('Q35', '18FXXQ35', '18F56Q35FAMILY'):
        return 'q35'
    if d in ('16F131XX', '16F132XX'):
        return f'pic{d.lower()}'
    raise ClbError(f'unknown device {device!r} (run `openclb devices`)')


def _read_text(p):
    with open(p, encoding='utf-8') as fh:
        return fh.read()


def _gather(inputs):
    """-> (files {name: text}, clb info or None, display name)"""
    if len(inputs) == 1 and inputs[0].lower().endswith('.clb'):
        from .clb2v import clbToVerilog
        info = clbToVerilog(_read_text(inputs[0]))
        return info['files'], info, os.path.basename(inputs[0])
    files = {}
    for p in inputs:
        if os.path.isdir(p):
            for n in sorted(os.listdir(p)):
                if re.search(r'\.s?v$', n):
                    files[n] = _read_text(os.path.join(p, n))
        elif p.lower().endswith('.clb'):
            raise ClbError('give a .clb file on its own')
        else:
            files[os.path.basename(p)] = _read_text(p)
    if not files:
        raise ClbError('no Verilog (.v / .sv) files given')
    return files, None, ' '.join(os.path.basename(p.rstrip('/\\')) for p in inputs)


def _q35_self_check(r, cycles=5000):
    """synth.mjs self-check: our bitstream vs the synthesized netlist, random inputs"""
    from .q35.sim import createSim, observables
    from .q35.netsim import createNetSim
    bs, ns = createSim(r['words']), createNetSim(r['nl'])
    srcs = list(dict.fromkeys(i['src'] for i in r['nl']['inputs']))
    outs = observables([o['target'] for o in r['nl']['outputs']])
    seed = 4242

    def rnd():
        nonlocal seed
        seed = (seed ^ (seed << 13)) & 0xFFFFFFFF
        seed ^= seed >> 17
        seed = (seed ^ (seed << 5)) & 0xFFFFFFFF
        return seed & 1
    for t in range(cycles):
        raw = {s: rnd() for s in srcs}
        f = lambda x: raw.get(x) or 0
        a, b = bs.step(f), ns.step(f)
        for o in outs:
            if a[o['kind']][o['index']] != b[o['kind']][o['index']]:
                return f"cycle {t} {o['kind']}{o['index']}"
    if len(bs.errors):
        return '; '.join(bs.errors)
    return None


def _write_if_changed(src_dir, out_dir):
    """copy the generated files, leaving unchanged ones untouched (so builds that depend on them do not rerun)"""
    os.makedirs(out_dir, exist_ok=True)
    changed = []
    for n in sorted(os.listdir(src_dir)):
        s, d = os.path.join(src_dir, n), os.path.join(out_dir, n)
        with open(s, 'rb') as fh:
            new = fh.read()
        if os.path.exists(d):
            with open(d, 'rb') as fh:
                if fh.read() == new:
                    continue
        with open(d, 'wb') as fh:
            fh.write(new)
        changed.append(n)
    return changed


# Files a build writes only with --keep: they record and check the result, but the firmware needs only
# bitstream.S / bitstream.c and clb_output_mappings.h (since 0.1.3; before, the first three were always written).
EXTRA_FILES = ('bitstream.json', 'out.fasm', 'timing.txt', 'synth.json', 'yosys.log')
_FASM_LINE = re.compile(r'^[A-Z][A-Za-z0-9_]*(\.[A-Za-z0-9_\[\]:]+)+( = \S+)?$')


def _openclb_extra(path):
    """True if an existing extra file looks like openclb wrote it (so a build without --keep may delete it)"""
    n = os.path.basename(path)
    try:
        with open(path, encoding='utf-8', errors='replace') as fh:
            text = fh.read(4 << 20)
    except OSError:
        return False
    if n == 'bitstream.json' or n == 'synth.json':
        import json
        try:
            d = json.loads(text)
        except ValueError:
            return False
        if n == 'bitstream.json':
            return isinstance(d, dict) and set(d) == {'clb', 'bitstream'}
        return isinstance(d, dict) and str(d.get('creator', '')).startswith('Yosys') and 'modules' in d
    if n == 'out.fasm':
        lines = [l.strip() for l in text.splitlines() if l.strip()]
        return bool(lines) and all(l.startswith('#') or _FASM_LINE.match(l) for l in lines)
    if n == 'timing.txt':
        return text.startswith('timing estimate')
    if n == 'yosys.log':
        return 'yosys -- Yosys Open SYnthesis Suite' in '\n'.join(text.splitlines()[:6])
    return False


def _autoload_check(fam, addr, nwords, part=None):
    """--autoload: the start-up loader reads from CLBSA * 256 (PIC18: bytes, PIC16: words). Returns the range text."""
    if fam == 'pic16f131xx':
        raise ClbError('--autoload: the PIC16F131xx has no automatic CLB configuration at start-up (no CLBSU/CLBSA)')
    if addr % 256:
        raise ClbError(f'--autoload 0x{addr:X}: must be a multiple of 0x100 (CLBSA is the high byte of the address)')
    if addr >> 8 > 0xFF:
        raise ClbError(f'--autoload 0x{addr:X}: CLBSA is one byte, so the address must be below 0x10000')
    from .autoload import END_WORDS
    unit = 2 if fam == 'q35' else 1
    end = addr + unit * nwords
    if fam == 'q35' and end + unit * END_WORDS > 0x10000:
        raise ClbError(f'--autoload 0x{addr:X}: the bitstream ({2 * nwords} bytes) and its {2 * END_WORDS}-byte end '
                       f'marker run past 0xFFFF')
    last = end + unit * END_WORDS
    if part and last > part.flash:
        top = (part.flash - unit * (nwords + END_WORDS)) & ~0xFF
        raise ClbError(f"--autoload 0x{addr:X}: the image ends at 0x{last - 1:X}, past the {part.name}'s flash "
                       f"(0x{part.flash:X} {'bytes' if fam == 'q35' else 'words'}); the highest usable address is 0x{top:X}")
    return (f"0x{addr:X}..0x{end - 1:X} ({'bytes' if fam == 'q35' else 'words'}), then {END_WORDS} zero words "
            f"to 0x{end + unit * END_WORDS - 1:X}")


# The first line of the firmware files. The back ends (q35/build.py, pic16/build.py) keep the JavaScript original's
# wording ("generated offline by clb-re/frontend…"), so their output stays byte-identical to it for the equivalence
# tests; `openclb build` rewrites that line to say who made the file and that it must not be edited (since 0.1.9).
_JS_HEADER = re.compile(r', generated offline by clb-re/frontend(?:16)? \(design: ([^)\n]*)\)')
HEADER_MARK = 'Generated by openclb'
# An earlier openclb (up to 0.1.8) wrote the JavaScript wording; both count as "written by openclb".
_OUR_FIRST_LINES = (HEADER_MARK, 'generated offline by')


def _rebrand(text):
    """Rewrite the first line of bitstream.S / bitstream.c / clb_output_mappings.h (see _JS_HEADER)"""
    first, nl, rest = text.partition('\n')
    m = _JS_HEADER.search(first)
    if not m:
        return text
    tail = first[m.end():].strip()            # ' */' (bitstream.S / .c) or '.' (the header, whose comment goes on)
    first = (first[:m.start()] + f'. {HEADER_MARK} from {m.group(1)}.\n'
             '   DO NOT EDIT: change the Verilog and rebuild (openclb build).' + (' */' if tail == '*/' else ''))
    return first + nl + rest


AUTOLOAD_H = """/* Automatic CLB configuration at start-up (openclb build --autoload): the bitstream is at {rng}
   (bitstream.S: an absolute psect; bitstream.c: __at()). The zero words after _end_ end the start-up image: the
   chip's start-up loader reads on after the bitstream as register writes, and without them the firmware may not
   start (seen on the PIC16F13276; openclb/autoload.py).
   Set these configuration bits in the firmware (where the other #pragma config lines are, e.g. MCC's config_bits.c):
     #pragma config CLBSU = ON      (the CLB is configured from CLBSA * 256 at start-up)
     #pragma config CPUHALT = OFF   (the CPU then runs normally)
     #pragma config CLBSA = 0x{sa:02X}
   The firmware no longer loads the bitstream (no CLB_Load / CLB16_Start). It still sets the CLB clock (CLBCLK), the
   PPS and the other CLB registers, and then sets the CLBCON enable bit (datasheet: "Automatic Configuration on
   Start-Up and CPU Executes Code"). Keep the range clear of the Storage Area Flash if SAF is enabled. */
#define CLB_AUTOLOAD_ADDR 0x{addr:X}
#define CLB_AUTOLOAD_CLBSA 0x{sa:02X}
"""


# Vendor-list wording in the back end's comments (kept there for the equivalence tests) that names only two devices
_OLD_132 = 'PIC16F132xx (PIC16F13256/76)'


def _defines(found):
    return ''.join(f'#define {name:24s} {value:5s} // {why}\n' for _, (name, value, why) in sorted(found.items()))


# PIC18-Q35 errata DS80001196B and DS80001199B, 1.1 (silicon A0): the CLB gets another signal than the one selected
_Q35_ERRATA = {
    'MFINTOSC': 'the CLB gets MFINTOSC 32 kHz instead of 500 kHz; route it through a CLC',
    'TX1': 'the CLB gets the U1TXIF flag instead; route it through a CLC',
    'TX2': 'the CLB gets the U2TXIF flag instead; route it through a CLC',
    'RX1': 'the CLB gets the U1RXIF flag instead; bring the pin in through CLBINxPPS',
    'RX2': 'the CLB gets the U2RXIF flag instead; bring the pin in through CLBINxPPS',
    'SDI1': 'the CLB gets SS1 instead; bring the pin in through CLBINxPPS',
}


def _q35_errata_notes(r):
    used = {i['port'].rsplit('_', 1)[0] for i in r['nl']['inputs']}
    return [f'  warning: input {s}: {why} (PIC18-Q35 errata DS80001196B / DS80001199B)'
            for s, why in _Q35_ERRATA.items() if s in used]


def _q35_port_defines(r):
    """clb_output_mappings.h, PIC18-Q35: a #define for every output port of the design. A pin output is CLBPPSOUT index
    n (0-7 = CLBOUTL0-7, 8-15 = CLBOUTH0-7): RxyPPS = 0x2E + n, TRISxyPPS = n + 1. A TRISCn port is named after its pin."""
    found = {}
    for o in r['nl']['outputs']:
        t = o['target']
        k, i = t['kind'], t.get('index')
        signal = (o.get('mapping') or {}).get('signal', '')
        out = f'CLBOUT{"L" if i < 8 else "H"}{i % 8}'
        if k == 'pin' and not signal:
            found[0, i] = (f'CLB_{out}_RXYPPS', f'0x{0x2E + i:02X}', f'RxyPPS = this puts {out} on pin Rxy')
            found[1, i] = (f'CLB_{out}_TRISPPS', str(1 + i),
                           f'TRISCnPPS = this lets {out} set the direction of RCn (keep TRISCn = 1; port C only)')
        elif signal.startswith('TRIS'):
            found[2, signal] = (f'CLB_{signal}_TRISPPS', str(1 + i), f'{signal}PPS = this ({out}; keep {signal} = 1)')
        elif signal:   # TMR2CLK, TMR4RST ...: the value for T2CKIPPS / T4INPPS
            reg = f'T{signal[3]}{"CKI" if signal.endswith("CLK") else "IN"}PPS'
            found[3, signal] = (f'CLB_{signal}_INPPS', f'0x{0x48 | (i - 8):02X}', f'{reg} = this ({out})')
        elif k == 'swout':
            port = f'SWOUT{"L" if i < 8 else "H"}{i % 8}'
            found[4, i] = (f'CLB_{port}_BIT', str(i % 8), f'CLB{port}: bit {i % 8} of CLB{port[:-1]}')
        elif k == 'irq':
            found[5, i] = (f'CLB_IRQ{i}_BIT', str(4 + i), f'CLB_IRQ{i}: flag CLB{i}IF, PIR1 bit {4 + i}')
    return _defines(found)


def _pic16_port_defines(r, part=None):
    """clb_output_mappings.h, PIC16: a #define for every PPS_OUTn, PPS_OEn, CLBSWOUTk and CLB_IRQk port of the design,
    usable without clb16.h. (Peripheral and trigger ports are listed by the back end.) Added here, not in pic16/build.py,
    whose text stays identical to the JavaScript original's."""
    p132 = r['device'] == 'pic16f132xx'
    found = {}
    for o in r['nl']['outputs']:
        t = o['target']
        k, i = t['kind'], t.get('index')
        if k == 'pin':
            found[0, i] = (f'CLB_PPS_OUT{i}_RXYPPS', f'0x{(0x36 if p132 else 0x24) + i:02X}',
                           f'RxyPPS = this puts CLBPPSOUT{i} on pin Rxy')
        elif k == 'oe' and p132:
            found[1, i] = (f'CLB_PPS_OE{i}_TRISPPS', str(1 + i),
                           f'TRISxyPPS = this lets CLBPPS_OE[{i}] drive pin Rxy (keep TRISxy = 1)'
                           + (f'; on the {part.name}: port {part.oe_port} only' if part else ''))
        elif k == 'swout' and 'trig' not in t:
            found[2, i] = (f'CLB_SWOUT{i}_BIT', str(i), f'CLBSWOUT{i}: bit {i} of CLBSWOUTH:L')
        elif k == 'irq':
            found[3, i] = (f'CLB_IRQ{i}_BIT', str(i), f'CLB_IRQ{i}: flag CLB1IF{i}, PIR7 bit {i}')
    return _defines(found)


def build_design(inputs, device=None, out_dir=None, top=None, symbol=None, seed=1, clkdiv=None, fclb=None, keep=False,
                 log=print, fmt='c', autoload=None):
    """Verilog / .clb -> bitstream files in out_dir. Returns the build result; raises ClbError on a design error."""
    from .yosys import synthesize
    files, info, name = _gather(inputs)
    if device is None:
        if info and info.get('device'):
            device = info['device']
        else:
            raise ClbError('--device is required (e.g. --device PIC18F56Q35)')
    fam = family_of(device)
    if info and info.get('device') and family_of(info['device']) != fam:
        raise ClbError(f"the .clb file is for {info['device']}, not {device}")
    top = top or (info['top'] if info else 'main')
    if out_dir is None:
        out_dir = os.path.join(os.path.dirname(os.path.abspath(inputs[0])), 'clb-out')
    netlist, ylog = synthesize(files, top)
    if fam == 'q35':
        from .q35.build import build, write_outputs
        from .q35 import timing
        if clkdiv not in (None, 1) or (info and info.get('clkdivSet') and info.get('clkdiv') != 1):
            log('note: the PIC18-Q35 CLB clock divider is set in firmware (CLBCLK / CLBDIV), not in the bitstream')
        r = build(netlist, seed=seed, top=top)
        for o in r['nl']['outputs']:
            signal = (o.get('mapping') or {}).get('signal', '')
            if re.fullmatch(r'TRIS[ABDEF][0-7]', signal):
                raise ClbError(f'{signal}: on the PIC18-Q35 only port C pins have TRISxyPPS (use TRISC0..TRISC7)')
        summary = f"PIC18-Q35: BLEs={len(r['pk']['bles'])}/128, routed in {r['rt']['iter'] + 1} iterations"
        notes = [f"  {o['mapping']['signal']} -> {o['mapping']['out']}:  {o['mapping']['firmware']}"
                 for o in r['nl']['outputs'] if o.get('mapping')]
        notes += _q35_errata_notes(r)
        ttext = timing.report(timing.analyze(r))
        bad = _q35_self_check(r)
    else:
        from .pic16.build import build, write_outputs, timing_text, self_check
        if clkdiv is None and info and info.get('clkdivSet'):
            clkdiv = info['clkdiv']
        r = build(netlist, device=fam, top=top, seed=seed, clkdiv=clkdiv)
        summary = (f"{fam}: BLEs={len(r['pk']['bles'])}/32 ({r['repairs']} pass-throughs added), "
                   f"slots={len(r['pk']['slotList'])}/16, clock divider /{r['clkdiv']}")
        notes = [f"  {m['port']} -> BLE {m['ble']} (in the bitstream; pin TRISxyPPS = {m['out'] + 1})" if fam == 'pic16f132xx'
                 else f"  {m['port']} -> BLE {m['ble']}:  CLB16_SetOutputEnable({m['out']}, CLB16_OE_BLE({m['ble']}));"
                 for m in r['oe']]
        ttext = timing_text(r, fclb)
        bad = self_check(r)
    if bad:
        raise ClbError(f'self-check failed (bitstream does not match the netlist): {bad}')
    tmp = tempfile.mkdtemp(prefix='openclb-')
    try:
        if autoload is not None:
            rng = _autoload_check(fam, autoload, len(r['words']), lookup(device))
        write_outputs(r, tmp, name, symbol, fmt, autoload)
        for fn in ('bitstream.S', 'bitstream.c', 'clb_output_mappings.h'):   # first line: "Generated by openclb ... DO NOT EDIT"
            p = os.path.join(tmp, fn)
            if os.path.exists(p):
                with open(p, encoding='utf-8', newline='') as fh:
                    text = fh.read()
                with open(p, 'w', encoding='utf-8', newline='') as fh:
                    text = _rebrand(text).replace(_OLD_132, 'PIC16F132xx')
                    # the TRISxyPPS value as the header's own #define (below), so clb16.h is not needed
                    fh.write(re.sub(r'CLB16_PPS_OE\((\d)\)', r'CLB_PPS_OE\1_TRISPPS', text))
        defines = _q35_port_defines(r) if fam == 'q35' else _pic16_port_defines(r, lookup(device))
        if defines:
            mp = os.path.join(tmp, 'clb_output_mappings.h')
            with open(mp, encoding='utf-8', newline='') as fh:
                h = fh.read()
            i = h.rindex('#endif')
            with open(mp, 'w', encoding='utf-8', newline='') as fh:
                fh.write(h[:i] + defines + h[i:])
        if autoload is not None:
            mp = os.path.join(tmp, 'clb_output_mappings.h')
            with open(mp, encoding='utf-8', newline='') as fh:
                h = fh.read()
            i = h.rindex('#endif')
            h = h[:i] + AUTOLOAD_H.format(rng=rng, sa=autoload >> 8, addr=autoload) + h[i:]
            with open(mp, 'w', encoding='utf-8', newline='') as fh:
                fh.write(h)
            notes = notes + [f'  autoload: bitstream at {rng}; firmware config: CLBSU = ON, CPUHALT = OFF, '
                             f'CLBSA = 0x{autoload >> 8:02X} (see clb_output_mappings.h)']
        with open(os.path.join(tmp, 'timing.txt'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(ttext.rstrip('\n') + '\n')
        if keep:
            import json
            with open(os.path.join(tmp, 'synth.json'), 'w', encoding='utf-8') as fh:
                json.dump(netlist, fh, separators=(',', ':'))
            with open(os.path.join(tmp, 'yosys.log'), 'w', encoding='utf-8') as fh:
                fh.write(ylog or '')
        else:
            # without --keep only the firmware files are written; earlier openclb extras in out_dir would no longer
            # match the bitstream, so remove them (only files that look like openclb's: see _openclb_extra)
            for n in EXTRA_FILES:
                p = os.path.join(tmp, n)
                if os.path.exists(p):
                    os.remove(p)
                d = os.path.join(out_dir, n)
                if os.path.exists(d):
                    if _openclb_extra(d):
                        os.remove(d)
                        log(f'removed {d} (an earlier build\'s; written only with --keep now)')
                    else:
                        log(f'note: {d} was left alone (not recognised as an openclb file)')
        changed = _write_if_changed(tmp, out_dir)
        # the other format's file from an earlier openclb build would define the same labels: remove it (only if
        # openclb wrote it, i.e. its first line carries openclb's header, today's or the one before 0.1.9)
        other = os.path.join(out_dir, 'bitstream.S' if fmt == 'c' else 'bitstream.c')
        if os.path.exists(other):
            with open(other, encoding='utf-8', errors='replace') as fh:
                first = fh.readline()
            ours = any(mark in first for mark in _OUR_FIRST_LINES)
            if ours:
                os.remove(other)
                log(f'removed {other} (replaced by bitstream.{"c" if fmt == "c" else "S"}; the two define the same labels)')
            else:
                log(f'warning: {other} exists and was not written by openclb; it may define the same labels')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    log(f"{summary} -> {out_dir}" + ('' if changed else ' (unchanged)'))
    for n in notes:
        log(n)
    log(ttext.rstrip('\n'))
    log('self-check: bitstream matches netlist (5000 cycles)')
    return r


def copy_drivers(device, out_dir, log=print):
    fam = family_of(device)
    sub, names = DRIVERS[fam]
    src = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'drivers', sub)
    os.makedirs(out_dir, exist_ok=True)
    for n in names:
        shutil.copyfile(os.path.join(src, n), os.path.join(out_dir, n))
        log(f'wrote {os.path.join(os.path.abspath(out_dir), n)}')


SELFTEST = {
    'q35': ('PIC18F56Q35', """
module main(input CLK, input CLBINL0_sync, input CLBINL1_async,
            output CLBOUTL0_async, output CLBOUTL1_async, output CLBOUTL2_async, output CLBOUTL3_async, output CLB_IRQ0);
  reg [3:0] c;
  always @(posedge CLK) if (CLBINL0_sync) c <= c + 1;
  assign {CLBOUTL3_async, CLBOUTL2_async, CLBOUTL1_async, CLBOUTL0_async} = c ^ {4{CLBINL1_async}};
  assign CLB_IRQ0 = &c;
endmodule
"""),
    'pic16f131xx': ('PIC16F13145', """
module main(input CLK, input CLBIN0PPS_sync, input CLBIN1PPS_async,
            output PPS_OUT0, output PPS_OUT1, output PPS_OUT2, output PPS_OUT3, output CLB_IRQ0);
  reg [3:0] c;
  always @(posedge CLK) if (CLBIN0PPS_sync) c <= c + 1;
  assign {PPS_OUT3, PPS_OUT2, PPS_OUT1, PPS_OUT0} = c ^ {4{CLBIN1PPS_async}};
  assign CLB_IRQ0 = &c;
endmodule
"""),
}
SELFTEST['pic16f132xx'] = ('PIC16F13276', SELFTEST['pic16f131xx'][1])


def selftest(log=print):
    """build a small design for each family and check the bitstream against the netlist in simulation"""
    ok = 0
    work = tempfile.mkdtemp(prefix='openclb-selftest-')
    try:
        for fam, (dev, text) in SELFTEST.items():
            d = os.path.join(work, fam)
            os.makedirs(d)
            with open(os.path.join(d, 'main.v'), 'w', encoding='utf-8') as fh:
                fh.write(text)
            try:
                build_design([os.path.join(d, 'main.v')], device=dev, out_dir=os.path.join(d, 'out'), log=lambda *_: None,
                             fmt='S')   # counts the DW lines of bitstream.S
                with open(os.path.join(d, 'out', 'bitstream.S'), encoding='utf-8') as fh:
                    n = sum(1 for l in fh if l.strip().startswith('DW'))
                log(f'PASS {dev:12s} {n} words, bitstream matches the netlist in simulation')
                ok += 1
            except Exception as e:   # report and carry on
                log(f'FAIL {dev:12s} {type(e).__name__}: {e}')
    finally:
        shutil.rmtree(work, ignore_errors=True)
    log(f'{ok}/{len(SELFTEST)} passed')
    return ok == len(SELFTEST)


def main(argv=None):
    ap = argparse.ArgumentParser(prog='openclb', description='Offline Verilog -> CLB bitstream for PIC18-Q35 and PIC16F131xx/132xx.')
    ap.add_argument('--version', action='version', version=f'openclb {__version__}')
    sp = ap.add_subparsers(dest='cmd', metavar='command')
    b = sp.add_parser('build', help='Verilog or .clb -> bitstream.c (or .S) and clb_output_mappings.h '
                                    '(--keep: also bitstream.json, out.fasm, timing.txt, synth.json, yosys.log)')
    b.add_argument('inputs', nargs='+', help='.v/.sv files, a folder of them, or one .clb file from the CLB Synthesizer')
    b.add_argument('-d', '--device', help='e.g. PIC18F56Q35, PIC16F13145, PIC16F13276 (optional for a .clb file)')
    b.add_argument('-o', '--out', help='output folder (default: clb-out next to the first input)')
    b.add_argument('--top', help='top module (default main)')
    b.add_argument('--symbol', help='label stem: start_<sym>/end_<sym> (default clb_config: start_clb_config, as MCC)')
    b.add_argument('--seed', type=int, default=1, help='placement seed (default 1)')
    b.add_argument('--clkdiv', type=int, choices=[1, 2, 4, 8, 16, 32, 64, 128], help='PIC16 clock divider (default: the design attribute)')
    b.add_argument('--fclb', type=float, help='PIC16: CLB clock source in MHz, to warn when the logic is too slow for it')
    b.add_argument('--keep', action='store_true',
                   help='also write the record files: bitstream.json, out.fasm, timing.txt, synth.json, yosys.log '
                        '(by default only bitstream.c/.S and clb_output_mappings.h are written, and earlier openclb '
                        'record files in the output folder are removed)')
    b.add_argument('--format', choices=['c', 'S'], default='c',
                   help='c (default since 0.1.5): bitstream.c, so the project needs no assembler file: a word-aligned '
                        'const array on the PIC18-Q35, XC8 inline asm in a never-called function on the PIC16 '
                        '(clb_output_mappings.h declares start_<sym>/end_<sym>); S: bitstream.S, the MCC-style '
                        'assembler file (the default up to 0.1.4)')
    b.add_argument('--autoload', type=lambda s: int(s, 0), metavar='ADDR',
                   help='PIC18-Q35 / PIC16F132xx: put the bitstream at ADDR (a multiple of 0x100; bytes on the PIC18, words '
                        'on the PIC16) for the automatic CLB configuration at start-up (CLBSU = ON, CLBSA = ADDR >> 8), '
                        'e.g. 0xFB00 (PIC18F56Q35) or 0x3F00 (PIC16F13276)')
    dr = sp.add_parser('drivers', help='copy the C loader/driver for a device into a folder')
    dr.add_argument('-d', '--device', required=True)
    dr.add_argument('-o', '--out', default='.', help='output folder (default: current folder)')
    sp.add_parser('devices', help='list the supported devices')
    sp.add_parser('selftest', help='build a small design for each family and check it in simulation')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'build':
            build_design(a.inputs, a.device, a.out, a.top, a.symbol, a.seed, a.clkdiv, a.fclb, a.keep, fmt=a.format,
                         autoload=a.autoload)
        elif a.cmd == 'drivers':
            copy_drivers(a.device, a.out)
        elif a.cmd == 'devices':
            for k, v in FAMILIES.items():
                print(f'{k:12s} {v}')
                unit = 'bytes' if k == 'q35' else 'words'
                for d in DEVICES.values():
                    if d.family == k:
                        oe = f', TRISxyPPS on port {d.oe_port}' if d.oe_port else ''
                        print(f'    {d.name:12s} {d.pins:2d} pins, {d.flash:5d} {unit} of flash{oe}')
        elif a.cmd == 'selftest':
            return 0 if selftest() else 1
        else:
            ap.print_help()
            return 2
    except (ClbError, OSError) as e:
        print(f'openclb: error: {e}', file=sys.stderr)
        return 1
    except Exception as e:
        from .yosys import YosysError
        if isinstance(e, YosysError):
            print(f'openclb: error: {e}', file=sys.stderr)
            return 1
        raise
    return 0


if __name__ == '__main__':
    sys.exit(main())
