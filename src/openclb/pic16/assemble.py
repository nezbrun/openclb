"""FASM -> PIC16F131xx / PIC16F132xx CLB bitstream (port of clb-re/tools/assemble16.js; decode in
clb-re/FORMAT-16f13145.md and FORMAT-16f13276.md).

Layout summary (bit b of the stream = word floor(b/14), bit b%14 of that word, LSB first):
  - BLEs come in triples (n = 3k, 3k+1, 3k+2) of 112 bits (8 words) at 112k. Each BLE has 37 bits: LUT 16,
    four 5-bit LUT-input selects LI0..LI3 (= datasheet inputs A..D), flop select. The three BLEs of a triple use
    three different interleaved layouts (P, R, Q below); bit 23 of each triple is spare.
  - "Virtual BLEs" 32..38 continue the same layouts and hold the rest:
      32..35: input slots 0..15 (slot s = LI field s%4 of vBLE 32+s/4 holds the source, LUT nibble s%4 its mode)
      36:     outputs (2 bits each in LI fields) and interrupts (LI.4 + LUT nibble bits 0..1)
      37:     counter (reset/stop sources, control, count-bit output selects)
      38:     clock divider (LI0 bits 0..2)
"""
import json
import math
import os
import re

from ..util import ClbError

NBITS = 102 * 14
# offsets inside a 112-bit triple, by n % 3 (0 = P, 1 = R, 2 = Q)
LAY = {
    0: {'LUT': [10, 11, 12, 13, 1, 2, 3, 4, 19, 20, 21, 22, 37, 38, 39, 40],
        'LI': [[5, 6, 7, 8, 9], [24, 25, 26, 27, 0], [14, 15, 16, 17, 18], [32, 33, 34, 35, 36]], 'FS': 41},
    1: {'LUT': [28, 29, 30, 31, 47, 48, 49, 50, 66, 67, 68, 69, 56, 57, 58, 59],
        'LI': [[51, 52, 53, 54, 55], [42, 43, 44, 45, 46], [61, 62, 63, 64, 65], [79, 80, 81, 82, 83]], 'FS': 60},
    2: {'LUT': [75, 76, 77, 78, 94, 95, 96, 97, 85, 86, 87, 88, 103, 104, 105, 106],
        'LI': [[70, 71, 72, 73, 74], [89, 90, 91, 92, 93], [108, 109, 110, 111, 84], [98, 99, 100, 101, 102]], 'FS': 107},
}


def base(n):
    return 112 * (n // 3)


def posLUT(n, i):
    return base(n) + LAY[n % 3]['LUT'][i]


def posLI(n, x, j):
    return base(n) + LAY[n % 3]['LI'][x][j]


def posFS(n):
    return base(n) + LAY[n % 3]['FS']


SYNC = {'ASYNC': 0, 'SYNC': 1, 'POSEDGE': 3, 'NEGEDGE': 7}
# counter fields: absolute bit lists, LSB first
CNT = {
    'RESET': [1400, 1401, 1402, 1403, 1404], 'STOP': [1423, 1424, 1425, 1426, 1427], 'CTRL': [1411, 1412, 1413],
    'SEL': {'A1': [1395, 1396, 1397], 'A2': [1398, 1399, 1372], 'B1': [1373, 1374, 1375], 'B2': [1386, 1387, 1388],
            'C1': [1389, 1390, 1391], 'C2': [1392, 1393, 1394], 'D1': [1405, 1406, 1407], 'D2': [1408, 1409, 1410]},
}


def bleIndex(c, r):
    return 4 * r + c   # FASM BLE_C<c>R<r>: 4 columns x 8 rows


# Devices. pic16f131xx (PIC16F13145 ...): 102 words = the 1428-bit core below.
# pic16f132xx (PIC16F13256/76): 108 words = an 84-bit header, then the same core (bits 84..1511 = core 0..1427).
# Decoded 2026-11-24 from 67 PIC16F13276 samples (clb-re/FORMAT-16f13276.md): input-source MUX is 6 bits, bit 5 in the
# slot's mode nibble bit 0 (unused on the PIC16F131xx).
# Header (measured on silicon, experiment 3): 24 module-output fields of 3 bits, 4 per 14-bit word (bits 12-13 unused).
# Field f = 6c + i is FASM MODULE_OUT_C<c>R8.OPAD<i>_O.BLE_R<r>: value r = 1..7 selects BLE C<c>R<r> (BLE 4r + c),
# 0 = off (constant 0; row 0 cannot be selected). Fields 0..15 = CLBSWOUT0..15, fields 16..23 = CLBPPS_OE0..7.
DEVICES = {
    'pic16f131xx': {'words': 102, 'header': 0},
    'pic16f132xx': {'words': 108, 'header': 84},
}


def HDR_FIELD(f):
    return [14 * (f >> 2) + 3 * (f & 3) + k for k in range(3)]   # header bit positions of field f


def MOD_SWOUT(k):
    return k


def MOD_OE(n):
    return 16 + n


OE0_ROW = HDR_FIELD(MOD_OE(0))  # [56, 57, 58]

_RE_LUT = re.compile(r"^BLE_C(\d)R(\d)\.BLE0\.LUT\.INIT\[15:0\] = 16'b([01]{16})$", re.ASCII)
_RE_FS = re.compile(r'^BLE_C(\d)R(\d)\.BLE0\.FLOPSEL\.(ENABLE|DISABLE)$', re.ASCII)
_RE_LI = re.compile(r'^BLE_C(\d)R(\d)\.BLE0_LI(\d)\.(\S+)$', re.ASCII)
_RE_SRC_BLE = re.compile(r'^BLE_C(\d)R(\d)$', re.ASCII)
_RE_SRC_IN = re.compile(r'^IN(\d+)$', re.ASCII)
_RE_SRC_SWIN = re.compile(r'^CLBSWIN(\d+)$', re.ASCII)
_RE_SRC_CNT = re.compile(r'^COUNT_IS_[A-D]([12])$', re.ASCII)
_RE_MUX5 = re.compile(r"^PINCFG\.IN(\d+)\.MUX\[4:0\] = 5'b([01]{5})$", re.ASCII)
_RE_MUX6 = re.compile(r"^PINCFG\.IN(\d+)\.MUX\[5:0\] = 6'b([01]{6})$", re.ASCII)
_RE_MOD = re.compile(r'^MODULE_OUT_C([0-3])R8\.OPAD([0-5])_O\.BLE_R([1-7])$', re.ASCII)
_RE_SYNC = re.compile(r'^PINCFG\.IN(\d+)\.SYNCMODE\.(\w+)$', re.ASCII)
_RE_OPAD = re.compile(r'^OPAD_C4R(\d)\.OPAD0_O\.BLE_C(\d)$', re.ASCII)
_RE_INTPAD = re.compile(r'^INTPAD_C5R(\d)\.OPAD0_O\.BLE_C(\d)(_N)?$', re.ASCII)
_RE_DIV = re.compile(r'^SYSCFG\.CLKDIV\.DIV(\d+)$', re.ASCII)
_RE_CNTSRC = re.compile(r'^CNT_X0R1\.CNT0_(RESET|STOP)\.BLE_C(\d)R(\d)$', re.ASCII)
_RE_CNTSEL = re.compile(r'^CNT_X0R1\.COUNT_IS_([A-D][12])\.COUNT_IS_(\d)$', re.ASCII)
# (re.ASCII: JS \d and \w are ASCII-only)


def assemble(fasm_text, device='pic16f131xx'):
    """FASM text -> {'words', 'bits', 'core', 'header', 'unhandled'} (as assemble16.js assemble(text, {device}))."""
    dev = DEVICES.get(device or 'pic16f131xx')
    if not dev:
        raise ClbError(f'unknown device {device}')
    b = [0] * NBITS
    h = [0] * dev['header']
    unhandled = []

    def set_(p, v):
        if p < NBITS:
            b[p] = v & 1

    def setField(ps, v):
        for j, p in enumerate(ps):
            set_(p, (v >> j) & 1)

    # defaults: LUT 0, selects 31, flop select 1, input slots source 31 / SYNC, counter control 111
    for n in range(32):
        for x in range(4):
            for j in range(5):
                set_(posLI(n, x, j), 1)
        set_(posFS(n), 1)

    def slot(s, src, mode):
        n, x = 32 + (s >> 2), s % 4
        if src is not None:
            for j in range(5):
                set_(posLI(n, x, j), (src >> j) & 1)
        if mode is not None:
            for j in range(3):
                set_(posLUT(n, 4 * x + 3 - j), (mode >> j) & 1)  # mode bit2..0 in nibble bits 1..3

    for s in range(16):
        slot(s, 31, SYNC['SYNC'])
    setField(CNT['CTRL'], 7)

    for line in re.split(r'\r?\n', fasm_text):
        line = re.sub(r'#.*', '', line).strip(' \t\n\r\x0b\x0c ﻿')
        if not line:
            continue
        m = _RE_LUT.fullmatch(line)
        if m:
            n, v = bleIndex(int(m[1]), int(m[2])), int(m[3], 2)
            for i in range(16):
                set_(posLUT(n, i), (v >> i) & 1)
            continue
        m = _RE_FS.fullmatch(line)
        if m:
            set_(posFS(bleIndex(int(m[1]), int(m[2]))), 1 if m[3] == 'ENABLE' else 0)
            continue
        m = _RE_LI.fullmatch(line)
        if m:
            n, x, src = bleIndex(int(m[1]), int(m[2])), int(m[3]), m[4]
            code = None
            mm = _RE_SRC_BLE.fullmatch(src)
            if mm:
                code = bleIndex(int(mm[1]), int(mm[2])) % 8
            elif _RE_SRC_IN.fullmatch(src):
                code = 8 + int(_RE_SRC_IN.fullmatch(src)[1]) % 4
            elif _RE_SRC_SWIN.fullmatch(src):
                code = 12 + int(_RE_SRC_SWIN.fullmatch(src)[1]) % 8
            elif _RE_SRC_CNT.fullmatch(src):
                code = 20 + (int(_RE_SRC_CNT.fullmatch(src)[1]) - 1)
            if code is None:
                unhandled.append(line)
                continue
            for j in range(5):
                set_(posLI(n, x, j), (code >> j) & 1)
            continue
        m = _RE_MUX5.fullmatch(line)
        if m:
            slot(int(m[1]), int(m[2], 2), None)
            continue
        m = _RE_MUX6.fullmatch(line)
        if m and dev['header']:
            s, v = int(m[1]), int(m[2], 2)
            slot(s, v & 31, None)
            set_(posLUT(32 + (s >> 2), 4 * (s % 4)), v >> 5)   # source bit 5: the slot's mode nibble bit 0
            continue
        m = _RE_MOD.fullmatch(line)
        if m and dev['header']:
            for j, p in enumerate(HDR_FIELD(6 * int(m[1]) + int(m[2]))):
                h[p] = (int(m[3]) >> j) & 1
            continue
        m = _RE_SYNC.fullmatch(line)
        if m and m[2] in SYNC:
            slot(int(m[1]), None, SYNC[m[2]])
            continue
        m = _RE_OPAD.fullmatch(line)
        if m:
            r = int(m[1])
            x = r >> 1
            for j in range(2):
                set_(posLI(36, x, 2 * (r & 1) + j), (int(m[2]) >> j) & 1)
            continue
        m = _RE_INTPAD.fullmatch(line)
        if m:
            # IRQ k = BLE 8k..8k+7. The FASM site is row 2k+1; "BLE_Cc" = BLE (c, 2k+1), "BLE_Cc_N" = the row to the
            # north, BLE (c, 2k) (probe round 2: Q01/Q02/Q04). 3-bit local index in LI k bit 4 + LUT nibble k bits 0..1.
            bleRow = int(m[1]) - (1 if m[3] else 0)
            k, local = bleRow >> 1, 4 * (bleRow & 1) + int(m[2])
            setField([posLI(36, k, 4), posLUT(36, 4 * k), posLUT(36, 4 * k + 1)], local)
            continue
        m = _RE_DIV.fullmatch(line)
        if m:
            setField([posLI(38, 0, 0), posLI(38, 0, 1), posLI(38, 0, 2)], _log2_field(int(m[1])))
            continue
        m = _RE_CNTSRC.fullmatch(line)
        if m:
            setField(CNT[m[1]], bleIndex(int(m[2]), int(m[3])))
            continue
        if line == 'CNT_X0R1.MOD_CTRL.ENABLE':
            setField(CNT['CTRL'], 0)
            continue
        m = _RE_CNTSEL.fullmatch(line)
        if m:
            setField(CNT['SEL'][m[1]], int(m[2]))
            continue
        unhandled.append(line)
    all_ = h + b
    words = []
    for w in range(dev['words']):
        v = 0
        for k in range(14):
            v |= all_[14 * w + k] << k
        words.append(v)
    return {'words': words, 'bits': all_, 'core': b, 'header': h, 'unhandled': unhandled}


def _log2_field(n):
    """Math.log2(n) as the JS uses it in `(v >> j) & 1`: ToInt32 of the (possibly fractional) result."""
    if n <= 0:
        return 0   # log2(0) = -Infinity, ToInt32 -> 0
    v = math.log2(n)
    return int(v) & 0xFFFFFFFF if v >= 0 else 0


def _parse_hex(x):
    return int(x, 16)


def verify(dirname):
    """assemble16.js --verify: every sample's out.fasm must reproduce its bitstream.json. Returns (ok, lines)."""
    exact = total = 0
    diffAt, unh, lines = {}, {}, []
    for d in sorted(os.listdir(dirname)):
        bd = os.path.join(dirname, d, 'build')
        if not os.path.exists(os.path.join(bd, 'out.fasm')):
            continue
        total += 1
        with open(os.path.join(bd, 'bitstream.json'), encoding='utf-8') as fh:
            bj = json.load(fh)
        want = [_parse_hex(x) for x in bj['bitstream']]
        with open(os.path.join(bd, 'out.fasm'), encoding='utf-8', newline='') as fh:
            r = assemble(fh.read(), bj.get('clb'))
        for u in r['unhandled']:
            k = re.sub(r'\d+', '#', u)
            unh[k] = unh.get(k, 0) + 1
        bad = [p for p in range(len(r['bits'])) if ((want[p // 14] >> (p % 14)) & 1) != r['bits'][p]]
        if not bad:
            exact += 1
        else:
            for p in bad:
                diffAt[p] = diffAt.get(p, 0) + 1
            lines.append(f"DIFF {d.ljust(26)} {len(bad)} bits: {','.join(map(str, bad[:12]))}{' ...' if len(bad) > 12 else ''}")
    lines.append(f'\n{exact}/{total} samples reproduced bit-for-bit.')
    if unh:
        lines.append('Unhandled FASM patterns:\n' + '\n'.join(f'  {v}x {k}' for k, v in unh.items()))
    if diffAt:
        top = sorted(diffAt.items(), key=lambda kv: -kv[1])[:20]
        lines.append('Most frequent differing bits: ' + ' '.join(f'{p}({c})' for p, c in top))
    return exact == total, lines


def bitstream_json(words, device):
    return json.dumps({'clb': device, 'bitstream': ['0x' + format(w, '04X') for w in words]}, separators=(',', ':'))
