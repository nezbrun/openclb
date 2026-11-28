"""PIC16F131xx / PIC16F132xx simulator checks over the synthesizer samples (port of clb-re/frontend16/check16.js,
without its command line):

  check_samples(dir, cycles, only)   for every sample: (1) round trip: decode the vendor bitstream -> FASM -> assemble
                                     -> must equal the vendor words; (2) behaviour: vendor netlist (netsim) vs vendor
                                     bitstream (sim) under the same random stimulus, on every output the netlist drives
  dump(words)                        the decoded configuration as text lines
  compareFile(bit_file, sample_dir)  any bitstream vs a sample's netlist (e.g. Microchip's published bitstreams)
  mutate(sample_dir, cycles)         negative test: flip every bitstream bit in turn; list flips in used fields that
                                     went unnoticed
"""
import json as _json
import os
import re

from . import arch as A
from .sim import decode, roundTrip, createSim, compareSims, deviceOf
from .netsim import loadNetlist16, createNetSim
from .assemble import posLUT, posLI, posFS, CNT, NBITS
from ._js import num_str


def _s(v):
    if v is None:
        return 'undefined'
    return num_str(v) if isinstance(v, (int, float)) else str(v)


def _unique(xs):
    return list(dict.fromkeys(xs))


def readWords(f):
    """bitstream.json, or a .S/.s file with DW lines (MCC's clbBitstream.s, our bitstream.S)"""
    with open(f, encoding='utf-8', newline='') as fh:
        t = fh.read()
    if re.search(r'\.json$', f, re.I):
        return [int(x, 16) for x in _json.loads(t.lstrip('﻿'))['bitstream']]
    out = []
    for m in re.finditer(r'^\s*DW\s+(0x[0-9A-Fa-f]+|\d+)', t, re.I | re.M | re.ASCII):
        x = m[1]
        out.append(int(x[2:], 16) if x[:2].lower() == '0x' else int(x, 10))
    return out


read_words = readWords


def _load_json(p):
    with open(p, encoding='utf-8') as fh:
        return _json.load(fh)


def compareFile(bitFile, sampleDir, cycles=20000):
    """Any bitstream vs a sample's netlist (e.g. Microchip's published bitstream vs the re-synthesized design)."""
    words = readWords(bitFile)
    rt = roundTrip(words)
    nl = loadNetlist16(_load_json(os.path.join(sampleDir, 'build', 'synth.json')), 'main', deviceOf(words))
    targets, keys = [o['target'] for o in nl['outputs']], _unique(i['key'] for i in nl['inputs'])
    bs = createSim(words)
    c = compareSims(createNetSim(nl), bs, targets, keys, cycles, 12345)
    vendorWords = readWords(os.path.join(sampleDir, 'build', 'bitstream.json'))
    same = sum(1 for i, w in enumerate(words) if i < len(vendorWords) and w == vendorWords[i])
    return (('SAME BEHAVIOUR' if c['ok'] else f"DIFFERS at cycle {c['cycle']} on {c['output']['kind']}{_s(c['output']['index'])}")
            + f"  (round trip {str(len(rt['diff'])) + ' bits differ' if rt['diff'] else 'exact'}"
            + (', ' + '; '.join(rt['bad']) if rt['bad'] else '') + '; '
            + f"{same}/102 words equal to the re-synthesized bitstream"
            + ('; sim: ' + '; '.join(bs.errors) if len(bs.errors) else '') + ')')


def dump(words):
    """The decoded configuration, as text lines (check16.js --dump)."""
    d = decode(words)
    L = []

    def name(n):
        return f'BLE{n}(C{n % 4}R{n >> 2})'

    def liName(x, code):
        t = A.li_target(x, code)
        k = t['kind']
        return (f"BLE{t['index']}" if k == 'ble' else f"IN{t['index']}" if k == 'slot' else f"SWIN{t['index']}"
                if k == 'swin' else f"CNT_{t['sel']}" if k == 'count' else '-' if k == 'none' else f"?{t['code']}")

    for n, e in enumerate(d['bles']):
        if not e['lut']:
            continue   # unused (constant 0; older tool versions leave the input selects at 0, newer at 31)
        L.append(f"{name(n).ljust(13)} {'FF  ' if e['ff'] else 'comb'} LUT=0x{format(e['lut'], '04x')}  "
                 f"A={liName(0, e['li'][0])} B={liName(1, e['li'][1])} C={liName(2, e['li'][2])} D={liName(3, e['li'][3])}")
    for i, s in enumerate(d['slots']):
        if s['src'] != 31:
            L.append(f"IN{i}: {A.SOURCE_NAME.get(s['src']) or 'src' + str(s['src'])} "
                     f"{A.MODE_NAME.get(s['mode']) or 'mode' + str(s['mode'])}")
    L.append('PPS outputs: ' + ' '.join(f"{r}=BLE{o['ble']}" for r, o in enumerate(d['outputs'])))
    L.append('IRQs: ' + ' '.join(f"{k}=BLE{q['ble']}" for k, q in enumerate(d['irq'])))
    c = d['counter']
    L.append(f"Counter: {'enabled' if c['enabled'] else 'off (ctrl ' + format(c['ctrl'], 'b') + ')'}, "
             f"reset=BLE{c['reset']} stop=BLE{c['stop']}, " + ' '.join(f'{k}={v}' for k, v in c['sel'].items()))
    L.append(f"Clock divider: /{d['clkdiv']}")
    if d['warnings']:
        L.append('Warnings: ' + '; '.join(d['warnings']))
    return L


def mutate(sampleDir, cycles=400):
    """Negative test: flip each bit of the vendor bitstream in turn and see whether the netlist comparison notices.
    Flips the design cannot observe (unused BLEs, unused slots, other outputs' selects) are expected to pass;
    the report groups the unnoticed flips by field so they can be judged."""
    bd = os.path.join(sampleDir, 'build')
    words = readWords(os.path.join(bd, 'bitstream.json'))
    nl = loadNetlist16(_load_json(os.path.join(bd, 'synth.json')), 'main', deviceOf(words))
    targets, keys = [o['target'] for o in nl['outputs']], _unique(i['key'] for i in nl['inputs'])
    used = usedFields(decode(words), targets)
    caught, missedUsed = 0, []
    for p in range(NBITS):
        w = list(words)
        w[p // 14] ^= 1 << (p % 14)
        bs = createSim(w)
        c = compareSims(createNetSim(nl), bs, targets, keys, cycles, 777)
        if not c['ok'] or len(bs.errors):
            caught += 1
        elif p in used:
            missedUsed.append(f'{p}:{used[p]}')
    return {'caught': caught, 'missedUsed': missedUsed}


def usedFields(d, targets):
    """Bit positions of the fields the design depends on (BLEs in the fan-in cone of the observed outputs, their slots,
    output/IRQ selects, the counter if read). A flip there should normally be caught."""
    m = {}

    def mark(ps, what):
        for p in ps:
            m[p] = what

    seen, stack = set(), []
    for t in targets:
        if t['kind'] == 'pin':
            mark([posLI(36, t['index'] >> 1, 2 * (t['index'] & 1) + j) for j in (0, 1)], f"OUT{t['index']}")
            stack.append(d['outputs'][t['index']]['ble'])
        else:
            k = t['index']
            mark([posLI(36, k, 4), posLUT(36, 4 * k), posLUT(36, 4 * k + 1)], f'IRQ{k}')
            stack.append(d['irq'][k]['ble'])
    counter = False
    while stack:
        n = stack.pop()
        if n in seen:
            continue
        seen.add(n)
        e = d['bles'][n]
        mark([posFS(n)], f'BLE{n}.FS')
        # LUT entries are observable only for input combinations that can occur: unconnected inputs (code 31) read 0
        open_ = 0
        for x, code in enumerate(e['li']):
            if code == 31:
                open_ |= 1 << x
        for i in range(16):
            if not (i & open_):
                mark([posLUT(n, i)], f'BLE{n}.LUT{i}')
        for x, code in enumerate(e['li']):
            t = A.li_target(x, code)
            if t['kind'] == 'none':
                continue
            for j in range(5):
                mark([posLI(n, x, j)], f'BLE{n}.LI{x}')
            if t['kind'] == 'ble':
                stack.append(t['index'])
            if t['kind'] == 'slot':
                s = t['index']
                vn, sx = 32 + (s >> 2), s % 4
                for j in range(5):
                    mark([posLI(vn, sx, j)], f'IN{s}.SRC')
                mark([posLUT(vn, 4 * sx + k) for k in (1, 2, 3)], f'IN{s}.MODE')
            if t['kind'] == 'count':
                mark(CNT['SEL'][t['sel']], f"CNT.{t['sel']}")
                if not counter:
                    counter = True
                    mark(CNT['CTRL'], 'CNT.CTRL')
                    mark(CNT['RESET'], 'CNT.RESET')
                    mark(CNT['STOP'], 'CNT.STOP')
                    stack.extend([d['counter']['reset'], d['counter']['stop']])
    return m


def check_samples(samples_dir, cycles=3000, only='', log=print):
    """check16.js [samplesDir] [--cycles N] [--only PREFIX]. Returns (passed, total)."""
    passed = total = 0
    for d in sorted(os.listdir(samples_dir)):
        if only and not d.startswith(only):
            continue
        bd = os.path.join(samples_dir, d, 'build')
        sj, bj = os.path.join(bd, 'synth.json'), os.path.join(bd, 'bitstream.json')
        if not os.path.exists(sj) or not os.path.exists(bj):
            continue
        total += 1
        problems = []
        info = ''
        try:
            words = readWords(bj)
            rt = roundTrip(words)
            if rt['diff']:
                problems.append(f"round trip: {len(rt['diff'])} bits differ ({','.join(map(str, rt['diff'][:10]))})")
            if rt['bad']:
                problems.append('not expressible: ' + '; '.join(rt['bad']))
            nl = loadNetlist16(_load_json(sj), 'main', deviceOf(words))
            targets, keys = [o['target'] for o in nl['outputs']], _unique(i['key'] for i in nl['inputs'])
            bs = createSim(words)
            c = compareSims(createNetSim(nl), bs, targets, keys, cycles, 12345)
            if not c['ok']:
                problems.append(f"mismatch at cycle {c['cycle']} on {c['output']['kind']}{_s(c['output']['index'])}: "
                                f"netlist={_s(c['a'])} bitstream={_s(c['b'])}")
            if len(bs.errors):
                problems.append('bitstream sim: ' + '; '.join(bs.errors))
            info = (f"LUTs={str(len(nl['luts'])).rjust(2)} FFs={str(len(nl['ffs'])).rjust(2)}"
                    f"{' CNT' if nl['counters'] else '    '} in={len(keys)} out={len(targets)}")
        except Exception as e:  # noqa: BLE001 (reported per sample, as the JS does)
            problems.append(str(e))
        if not problems:
            passed += 1
        log(f"{'FAIL' if problems else 'PASS'} {d.ljust(28)} {info}{'  ' + ' | '.join(problems) if problems else ''}")
    log(f'\n{passed}/{total} samples: bitstream round trip exact and bitstream behaves like its netlist ({cycles} cycles).')
    return passed, total
