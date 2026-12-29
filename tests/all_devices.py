"""Every supported device (openclb.devices): build a design, then compile it with the device's driver in XC8, as
bitstream.c and bitstream.S, and with --autoload at the highest address where the part has it. The words in the hex
file are compared with the bitstream. No hardware is involved.

    python tests/all_devices.py [DEVICE ...]        needs XC8, the two device packs and openclb's dependencies
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'src'))
from openclb.autoload import END_WORDS                                      # noqa: E402
from openclb.cli import build_design, copy_drivers                          # noqa: E402
from openclb.devices import DEVICES                                         # noqa: E402
from openclb.util import ClbError                                           # noqa: E402

PACKS = os.path.join(os.path.expanduser('~'), '.mchp_packs', 'Microchip')


def newest(pattern):
    found = sorted(glob.glob(pattern), key=lambda p: [int(n) for n in re.findall(r'\d+', p)])
    if not found:
        sys.exit(f'not found: {pattern}')
    return found[-1]


XC8 = shutil.which('xc8-cc') or newest('C:/Program Files/Microchip/xc8/v*/bin/xc8-cc.exe')
DFP = {'pic16': newest(os.path.join(PACKS, 'PIC16F1xxxx_DFP', '*', 'xc8')),
       'q35': newest(os.path.join(PACKS, 'PIC18F-Q_DFP', '*', 'xc8'))}

DESIGN = {
    'q35': """module main(input CLK, output CLBOUTL0_async, output TRISC0, output CLBSWOUTL0_sync, output CLB_IRQ0);
  reg q = 0;  always @(posedge CLK) q <= ~q;
  assign CLBOUTL0_async = q;  assign TRISC0 = q;  assign CLBSWOUTL0_sync = q;  assign CLB_IRQ0 = q;
endmodule
""",
    'pic16f131xx': """module main(input CLK, output PPS_OUT0, output PPS_OE0, output CLB_IRQ0);
  reg q = 0;  always @(posedge CLK) q <= ~q;
  assign PPS_OUT0 = q;  assign PPS_OE0 = q;  assign CLB_IRQ0 = q;
endmodule
""",
    'pic16f132xx': """module main(input CLK, output PPS_OUT0, output PPS_OE0, output CLBSWOUT0, output CLB_IRQ0);
  reg q = 0;  always @(posedge CLK) q <= ~q;
  assign PPS_OUT0 = q;  assign PPS_OE0 = q;  assign CLBSWOUT0 = q;  assign CLB_IRQ0 = q;
endmodule
""",
}


def main_c(d, autoload, fmt):
    lines = ['#include <xc.h>', '#include <stdint.h>', '#include "clb_output_mappings.h"']
    if fmt == 'S':   # bitstream.S: the firmware declares the label itself
        lines.append(f"extern uint{32 if d.family == 'q35' else 16}_t start_clb_config;")
    if d.family == 'q35':
        lines.append('#include "clb_loader.h"')
        body = ['' if autoload else 'CLB_Load((uint32_t)&start_clb_config, 0, 0);', 'RC1PPS = CLB_CLBOUTL0_RXYPPS;',
                'TRISC0PPS = CLB_TRISC0_TRISPPS;', 'LATB = (uint8_t)(1u << CLB_IRQ0_BIT | 1u << CLB_SWOUTL0_BIT);', 'CLBCONbits.CLBEN = 1;']
    else:
        lines.append('#include "clb16.h"')
        body = ['' if autoload else 'CLB16_Start(CLB16_ADDR(start_clb_config), CLB16_CLK_HFINTOSC);',
                'RA2PPS = CLB_PPS_OUT0_RXYPPS;', 'CLB16_IrqClear(CLB_IRQ0_BIT);', 'CLB16_Enable();']
        if d.family == 'pic16f132xx':
            reg = f'CLB16_TRISA2PPS' if d.oe_port == 'A' else 'TRISC2PPS'
            body += [f'{reg} = CLB_PPS_OE0_TRISPPS;', 'LATA = (uint8_t)(CLB16_SwoutRead() >> CLB_SWOUT0_BIT);']
        else:
            body.append('CLB16_SetOutputEnable(0, CLB16_OE_BLE(CLB_PPS_OE0_BLE));')
    return '\n'.join(lines + ['void main(void) {'] + ['    ' + s for s in body if s] + ['    while (1) { }', '}', ''])


def hex_bytes(path):
    mem, base = {}, 0
    with open(path, encoding='ascii') as fh:
        for line in fh:
            n, addr, kind = int(line[1:3], 16), int(line[3:7], 16), int(line[7:9], 16)
            data = bytes.fromhex(line[9:9 + 2 * n])
            if kind == 4:
                base = int.from_bytes(data, 'big') << 16
            elif kind == 0:
                mem.update({base + addr + i: b for i, b in enumerate(data)})
    return mem


def one(d, fmt, autoload, work):
    out = os.path.join(work, f'{d.name}-{fmt}-{"auto" if autoload else "load"}')
    os.makedirs(out)
    v = os.path.join(out, 'main.v')
    with open(v, 'w', encoding='utf-8') as fh:
        fh.write(DESIGN[d.family])
    q35 = d.family == 'q35'
    unit = 2 if q35 else 1
    addr = None
    if autoload:
        nwords = 418 if q35 else 108
        addr = (d.flash - unit * (nwords + END_WORDS)) & ~0xFF
    r = build_design([v], device=d.name, out_dir=out, fmt=fmt, autoload=addr, log=lambda *_: None)
    copy_drivers(d.name, out, log=lambda *_: None)
    with open(os.path.join(out, 'main.c'), 'w', encoding='utf-8') as fh:
        fh.write(main_c(d, autoload, fmt))
    driver = 'clb_loader.c' if q35 else 'clb16.c'
    cmd = [XC8, f'-mcpu={d.name[3:]}', f'-mdfp={DFP["q35" if q35 else "pic16"]}', '-O2', '-I.', 'main.c', driver,
           'bitstream.' + fmt, '-o', 'fw.elf']
    p = subprocess.run(cmd, cwd=out, capture_output=True, text=True)
    text = p.stdout + p.stderr
    if p.returncode:
        raise ClbError('XC8: ' + ' | '.join(l for l in text.splitlines() if 'error' in l)[:400])
    if addr is not None:
        mem = hex_bytes(os.path.join(out, 'fw.hex'))
        want = list(r['words']) + [0] * END_WORDS
        at = addr if q35 else 2 * addr
        got = [mem.get(at + 2 * i, 0xFF) | mem.get(at + 2 * i + 1, 0xFF) << 8 for i in range(len(want))]
        mask = 0xFFFF if q35 else 0x3FFF
        if [g & mask for g in got] != [w & mask for w in want]:
            raise ClbError(f'the hex file does not hold the bitstream at 0x{addr:X}')
    return addr


def main(names):
    work = tempfile.mkdtemp(prefix='openclb-devices-')
    failed = 0
    try:
        for name in names or DEVICES:
            d = DEVICES[name]
            done, errors = [], []
            for fmt in ('c', 'S'):
                for autoload in ([False] if d.family == 'pic16f131xx' else [False, True]):
                    try:
                        addr = one(d, fmt, autoload, work)
                        done.append(f'.{fmt}' + (f' autoload 0x{addr:X}' if autoload else ''))
                    except Exception as e:   # report and carry on
                        errors.append(f'.{fmt}{" autoload" if autoload else ""}: {type(e).__name__}: {e}')
            failed += bool(errors)
            print(f'{"FAIL" if errors else "PASS"} {name:12s} {", ".join(done)}', *errors, sep='\n     ' if errors else ' ',
                  flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print(f'{len(names or DEVICES) - failed}/{len(names or DEVICES)} devices passed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main([n.upper() for n in sys.argv[1:]]))
