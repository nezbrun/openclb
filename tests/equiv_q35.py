"""Exact equivalence of the Python Q35 flow with the original JavaScript (clb-re/frontend, clb-re/tools/assemble.js).

  python tests/equiv_q35.py [--seeds 1,2,3] [--only asm,backend,sim,clb2v,math]

  asm      : assemble.py on every vendor sample's out.fasm == the vendor bitstream (as assemble.js --verify)
  backend  : build() on every sample's build/synth.json (+ firmware gen/synth.json) == run.js build(): same FASM text,
             same words, same attempt / route iterations / placement cost (per seed)
  sim      : sim.py and netsim.py step-for-step == sim.js / netsim.js (pin, pinPulse, swout, irq every cycle, with
             hold cycles), on the vendor bitstream and on our bitstream
  clb2v    : clb2v.py == clb2v.js on every design.clb (Q35, PIC16F13145, PIC16F13276 probe samples): identical files
  math     : math.pow / math.exp == V8 Math.pow / Math.exp bit for bit at the annealer's arguments
Exit status 0 only if everything is identical.
"""
import json
import math
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import (CLB_RE, PROJECT, FIRMWARE, SAMPLES, WORK, read_json, read_text, sample_dirs, vendor_words,
                     run_node, write_manifest)

from openclb.q35.assemble import assemble
from openclb.q35.build import build, bitstream_s
from openclb.q35.sim import createSim
from openclb.q35.netsim import createNetSim
from openclb.q35.pnr import loadNetlist
from openclb.clb2v import clbToVerilog
from openclb import jsmath

FAILS = []


def report(check, ok, total, extra=''):
    print(f'== {check}: {ok}/{total} identical{extra}')
    if ok != total:
        FAILS.append(check)


def check_asm():
    ok = 0
    items = sample_dirs(('build/out.fasm', 'build/bitstream.json'))
    for name, d in items:
        a = assemble(read_text(os.path.join(d, 'build', 'out.fasm')))
        ref = vendor_words(d)
        diffs = [i for i in range(418) if a['words'][i] != ref[i]]
        if not diffs and not a['unhandled']:
            ok += 1
        else:
            print(f'  DIFF {name}: words {diffs[:6]} unhandled {a["unhandled"][:3]}')
    report('assembler vs vendor bitstreams', ok, len(items))


def backend_cases():
    cases = [(f'sample:{os.path.basename(d)}', os.path.join(d, 'build', 'synth.json'))
             for _, d in sample_dirs(unique=False)]
    for fw in FIRMWARE:
        p = os.path.join(PROJECT, fw, 'gen', 'synth.json')
        if os.path.exists(p):
            cases.append((f'firmware:{fw}', p))
    return cases


def check_backend(seeds):
    cases = backend_cases()
    man = write_manifest('backend-manifest.json', [{'key': k, 'synth': p} for k, p in cases])
    for seed in seeds:
        out = os.path.join(WORK, f'backend-js-seed{seed}.json')
        t0 = time.perf_counter()
        run_node('backend.js', man, out, str(seed))
        js_wall = time.perf_counter() - t0
        js = read_json(out)
        ok, py_ms, js_ms_samples, py_ms_samples = 0, 0.0, 0.0, 0.0
        for key, p in cases:
            j = js[key]
            net = read_json(p)
            t = time.perf_counter()
            try:
                r = build(net, seed=seed)
                ms = (time.perf_counter() - t) * 1000
                py = {'fasm': r['fasm'], 'words': r['words'], 'attempt': r['attempt'], 'iter': r['rt']['iter'],
                      'bles': len(r['pk']['bles']), 'cost': r['pl']['cost'], 'pos': r['pl']['pos'],
                      's': bitstream_s(r['words'], 'x'),
                      'mappings': [o['mapping'] for o in r['nl']['outputs'] if o.get('mapping')]}
            except Exception as e:  # noqa: BLE001
                ms = (time.perf_counter() - t) * 1000
                py = {'error': str(e)}
            py_ms += ms
            if key.startswith('sample:'):
                py_ms_samples += ms
                js_ms_samples += j.get('ms', 0)
            jj = {k: v for k, v in j.items() if k != 'ms'}
            if 'error' in jj or 'error' in py:
                same = jj.get('error') == py.get('error')
            else:
                same = all(jj[k] == py[k] for k in jj)
            if same:
                ok += 1
            else:
                bad = [k for k in jj if jj.get(k) != py.get(k)]
                print(f'  DIFF {key} seed {seed}: {bad} js={str({k: jj.get(k) for k in bad})[:300]} '
                      f'py={str({k: py.get(k) for k in bad})[:300]}')
        n_s = sum(1 for k, _ in cases if k.startswith('sample:'))
        report(f'back end, seed {seed} ({n_s} sample dirs = 36 designs + {len(cases) - n_s} firmware)', ok, len(cases),
               f'  [time: samples JS {js_ms_samples:.0f} ms, Python {py_ms_samples:.0f} ms '
               f'(x{py_ms_samples / max(js_ms_samples, 1):.1f}); all cases Python {py_ms:.0f} ms, '
               f'JS {js["__total_ms"]:.0f} ms in-process, {js_wall * 1000:.0f} ms with node start-up]')


def _run(sim, sources, seed, cycles):
    s = seed & 0xFFFFFFFF

    def rnd():
        nonlocal s
        s = (s ^ (s << 13)) & 0xFFFFFFFF
        s ^= s >> 17
        s = (s ^ (s << 5)) & 0xFFFFFFFF
        return s & 1
    tr = []
    for t in range(cycles):
        raw = {}
        for src in sources:
            raw[src] = rnd()
        o = sim.step(lambda x, raw=raw: raw.get(x) or 0, (t % 997) < 2)
        tr.append(''.join(map(str, o['pin'])) + ''.join(map(str, o['pinPulse'])) + ''.join(map(str, o['swout']))
                  + ''.join(map(str, o['irq'])))
    return ' '.join(tr)


def check_sim(cycles=3000):
    items = sample_dirs()
    cases = []
    for name, d in items:
        net = read_json(os.path.join(d, 'build', 'synth.json'))
        ours = build(net, seed=1)['words']
        cases.append({'key': name, 'synth': os.path.join(d, 'build', 'synth.json'), 'bitstreams': [vendor_words(d), ours]})
    for fw in FIRMWARE:
        p = os.path.join(PROJECT, fw, 'gen', 'synth.json')
        if os.path.exists(p):
            cases.append({'key': fw, 'synth': p, 'bitstreams': [build(read_json(p), seed=1)['words']]})
    man = write_manifest('sim-manifest.json', cases)
    out = os.path.join(WORK, 'sim-js.json')
    run_node('simdump.js', man, out, str(cycles))
    js = read_json(out)
    ok_n = ok_b = n_b = 0
    t_py = 0.0
    for c in cases:
        j = js[c['key']]
        nl = loadNetlist(read_json(c['synth']))
        sources = list(dict.fromkeys(i['src'] for i in nl['inputs']))
        t = time.perf_counter()
        tr = _run(createNetSim(nl), sources, 12345, cycles)
        if tr == j['net']:
            ok_n += 1
        else:
            print(f'  DIFF netsim {c["key"]}: first cycle {_first(tr, j["net"])}')
        for w, jb in zip(c['bitstreams'], j['bits']):
            n_b += 1
            a, b = createSim(w), createSim(w)
            ta, tb = _run(a, sources, 12345, cycles), _run(b, list(range(64)), 777, cycles)
            errs = list(a.errors) + ['|'] + list(b.errors)
            if ta == jb['nlsrc'] and tb == jb['all'] and errs == jb['errors']:
                ok_b += 1
            else:
                print(f'  DIFF sim {c["key"]}: nlsrc@{_first(ta, jb["nlsrc"])} all@{_first(tb, jb["all"])} '
                      f'errors {errs} vs {jb["errors"]}')
        t_py += time.perf_counter() - t
    report(f'netsim ({cycles} cycles, hold every 997)', ok_n, len(cases))
    report(f'bitstream sim ({cycles} cycles x 2 stimuli, vendor + our bitstreams)', ok_b, n_b,
           f'  [Python sim time {t_py:.1f} s]')


def _first(a, b):
    a, b = a.split(' '), b.split(' ')
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return None if len(a) == len(b) else min(len(a), len(b))


def check_clb2v():
    roots = [SAMPLES, os.path.join(CLB_RE, 'samples-16f13145', 'unzipped'), os.path.join(CLB_RE, 'samples-16f13276', 'unzipped')]
    cases = []
    for root in roots:
        for d in sorted(os.listdir(root)):
            p = os.path.join(root, d, 'input', 'design.clb')
            if os.path.exists(p):
                cases.append({'key': f'{os.path.basename(os.path.dirname(root))}/{d}', 'clb': p})
    # extra .clb files elsewhere under clb-re (v1.0 files, firmware designs), if any
    for top in (CLB_RE, PROJECT):
        for dp, dn, fn in os.walk(top):
            dn[:] = [x for x in dn if x not in ('node_modules', '.git', 'unzipped')]
            for f in fn:
                if f.endswith('.clb'):
                    p = os.path.join(dp, f)
                    if not any(c['clb'] == p for c in cases):
                        cases.append({'key': os.path.relpath(p, PROJECT), 'clb': p})
    man = write_manifest('clb2v-manifest.json', cases)
    out = os.path.join(WORK, 'clb2v-js.json')
    run_node('clb2vdump.js', man, out)
    js = read_json(out)
    ok, n_err, v1 = 0, 0, 0
    for c in cases:
        j = js[c['key']]
        text = read_text(c['clb'])
        try:
            if 'documentModels' not in json.loads(text):
                v1 += 1
        except Exception:  # noqa: BLE001
            pass
        try:
            r = clbToVerilog(text)
            r = json.loads(json.dumps(r, allow_nan=False) if not _hasnan(r) else json.dumps(_nan_to_none(r)))
        except Exception as e:  # noqa: BLE001
            r = {'error': str(e)}
        if 'error' in j or 'error' in r:
            n_err += 1
            same = ('error' in j) == ('error' in r)
            if same and j['error'] != r['error']:
                print(f'  note {c["key"]}: both fail: JS "{j["error"]}" / Python "{r["error"]}"')
        else:
            same = j == r
        if same:
            ok += 1
        else:
            bad = [k for k in set(j) | set(r) if j.get(k) != r.get(k)]
            print(f'  DIFF clb2v {c["key"]}: {bad}')
    report(f'clb2v ({len(cases)} .clb files, {v1} of them v1.0, {n_err} rejected by both)', ok, len(cases))


def _hasnan(x):
    if isinstance(x, float):
        return math.isnan(x) or math.isinf(x)
    if isinstance(x, dict):
        return any(_hasnan(v) for v in x.values())
    if isinstance(x, list):
        return any(_hasnan(v) for v in x)
    return False


def _nan_to_none(x):   # JSON.stringify writes NaN / Infinity as null
    if isinstance(x, float) and (math.isnan(x) or math.isinf(x)):
        return None
    if isinstance(x, dict):
        return {k: _nan_to_none(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_nan_to_none(v) for v in x]
    return x


def check_math():
    out = os.path.join(WORK, 'math-js.json')
    run_node('mathdump.js', out)
    js = read_json(out)

    def hx(x):
        return struct.pack('>d', x).hex()
    def schedule(pow_, exp_):
        pw = []
        for iters in (20400, 21200, 26400, 71200):
            for it in range(iters):
                pw.append(hx(2.0 * pow_(0.002, it / iters)))
        ex = []
        iters = 71200
        for it in range(0, iters, 7):
            T = 2.0 * pow_(0.002, it / iters)
            dc = 1
            while dc <= 60:
                ex.append(hx(exp_(-dc / T)))
                dc += 1 + (it % 5)
        return pw, ex
    for label, (pw, ex) in (('openclb.jsmath', schedule(jsmath.pow, jsmath.exp)),
                            ('info only: C runtime math', schedule(math.pow, math.exp))):
        dp = sum(1 for a, b in zip(pw, js['pw']) if a != b)
        de = sum(1 for a, b in zip(ex, js['ex']) if a != b)
        if label.startswith('info'):
            print(f'   ({label}: pow differs from V8 in {dp}/{len(pw)}, exp in {de}/{len(ex)} schedule values)')
        else:
            report(f'{label}.pow == V8 Math.pow (annealing temperatures)', len(pw) - dp, len(pw))
            report(f'{label}.exp == V8 Math.exp (acceptance probabilities)', len(ex) - de, len(ex))
    # random arguments over wider ranges
    import random
    rnd = random.Random(5)
    E = [-rnd.random() * 50 for _ in range(20000)] + [rnd.uniform(-750, 750) for _ in range(10000)]
    P = ([(0.002, rnd.random()) for _ in range(20000)] + [(rnd.uniform(0, 10), rnd.uniform(-5, 5)) for _ in range(10000)]
         + [(rnd.uniform(-10, 10), float(rnd.randint(-40, 40))) for _ in range(2000)]
         + [(rnd.uniform(1e-300, 1e-200), rnd.uniform(-2, 2)) for _ in range(2000)])
    inp = write_manifest('mathcmp-in.json', {'exp': [hx(x) for x in E], 'pow': [[hx(a), hx(b)] for a, b in P]})
    out2 = os.path.join(WORK, 'mathcmp-js.json')
    run_node('mathcmp.js', inp, out2)
    o = read_json(out2)
    de = sum(1 for i, x in enumerate(E) if hx(jsmath.exp(x)) != o['exp'][i])
    dp = sum(1 for i, (a, b) in enumerate(P) if hx(jsmath.pow(a, b)) != o['pow'][i])
    report(f'openclb.jsmath.exp == V8 on {len(E)} random arguments', len(E) - de, len(E))
    report(f'openclb.jsmath.pow == V8 on {len(P)} random arguments', len(P) - dp, len(P))


def main():
    args = sys.argv[1:]
    seeds = [1]
    only = None
    if '--seeds' in args:
        seeds = [int(x) for x in args[args.index('--seeds') + 1].split(',')]
    if '--only' in args:
        only = set(args[args.index('--only') + 1].split(','))
    for name, fn in (('asm', check_asm), ('backend', lambda: check_backend(seeds)), ('sim', check_sim),
                     ('clb2v', check_clb2v), ('math', check_math)):
        if only is None or name in only:
            fn()
    print('\nALL IDENTICAL' if not FAILS else f'\nNOT IDENTICAL: {FAILS}')
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
