"""Equivalence of the Python PIC16 flow (openclb.pic16, openclb.q35.timing) with the JavaScript reference
(18f56q35-001-clb/clb-re/frontend16, tools/assemble16.js, frontend/timing.js).

  python tests/equiv_pic16.py [section ...]       sections (default: all):
    v8sort     V8's Array.prototype.sort call sequence with a random comparator (pnr16 shuffles this way)
    assemble   assemble16 --verify: Python == vendor bitstream, and the same report text as the JS
    place      every sample's build/synth.json placed by JS and Python (seed 1): identical FASM, words, repairs, ...
    firmware   the same on the firmware projects' gen*/synth.json (16f13145-001-clb, 16f13276-001-clb)
    sims       sim16 (3 counter models) on the vendor bitstream and netsim16 on the vendor netlist: identical outputs
               every cycle (md5 over pin, irq, oe, swout, ble, count of all 3000 cycles) and identical sim errors
    check16    check16.js report == Python check.check_samples report
    selftest   run16.js --selftest report == Python build.selftest report (timings stripped)
    timing     timing16 --selftest / --measured-check and timing.js --measured-check: same report text
    q35timing  openclb.q35.timing.analyze vs frontend/timing.js analyze on the Q35 samples (JS pack dumped to JSON,
               and the Python Q35 build when it reproduces the JS placement)
    synth      synth16 --selftest via openclb.yosys (behavioural: Yosys 0.71 names cells differently from the JS build)
    speed      JS vs Python wall time of the 59-sample PIC16F131xx placement

Needs Node 18 (NODE18 below) for the JS references. JS drivers are written to SCRATCH. Exit code 0 = all identical.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'src'))

MPLAB = r'C:\Users\howar\OneDrive\myprojectsshare\VSCode\MPLAB'
CLBRE = os.environ.get('CLBRE', os.path.join(MPLAB, '18f56q35-001-clb', 'clb-re'))
FE16 = os.path.join(CLBRE, 'frontend16')
NODE18 = os.environ.get('NODE18', r'C:\Users\howar\.mplab\app-finder\apps\node\v18.20.6\node-v18.20.6-win-x64\node.exe')
SCRATCH = os.environ.get('OPENCLB_SCRATCH', r'C:\Users\howar\AppData\Local\Temp\openclb-pic16-port')
SAMPLES = {'pic16f131xx': os.path.join(CLBRE, 'samples-16f13145', 'unzipped'),
           'pic16f132xx': os.path.join(CLBRE, 'samples-16f13276', 'unzipped')}
FIRMWARE = {'pic16f131xx': os.path.join(MPLAB, '16f13145-001-clb'), 'pic16f132xx': os.path.join(MPLAB, '16f13276-001-clb')}
Q35_SAMPLES = os.path.join(CLBRE, 'samples', 'unzipped')

from openclb.pic16 import assemble as P_asm, build as P_build, check as P_check, timing as P_timing  # noqa: E402
from openclb.pic16.sim import createSim, rng  # noqa: E402
from openclb.pic16.netsim import loadNetlist16, createNetSim  # noqa: E402
from openclb.q35 import timing as Q_timing  # noqa: E402

JS = r"""
const FE16 = process.env.FE16;
const fs = require('fs'), path = require('path'), crypto = require('crypto');
const [, , cmd, jobsFile, outFile] = process.argv;
const jobs = JSON.parse(fs.readFileSync(jobsFile, 'utf8'));
const out = []; const t0 = Date.now();
if (cmd === 'place') {
  const { build, selfCheck, writeOutputs, timingText } = require(path.join(FE16, 'run16.js'));
  for (const j of jobs) {
    try {
      const r = build(JSON.parse(fs.readFileSync(j.synth, 'utf8')), { device: j.device, seed: j.seed });
      const o = { name: j.name, fasm: r.fasm, words: r.words, repairs: r.repairs, attempt: r.attempt, clkdiv: r.clkdiv,
        oe: r.oe, trig: r.trig, periph: r.periph, nbles: r.pk.bles.length, device: r.device };
      if (j.outdir) {   // the files run16.js writes, its timing text and its self-check
        writeOutputs(r, j.outdir, path.basename(j.synth));
        o.files = Object.fromEntries(['out.fasm', 'bitstream.json', 'bitstream.S', 'clb_output_mappings.h']
          .map(f => [f, fs.readFileSync(path.join(j.outdir, f), 'utf8')]));
        o.timing = [undefined, 4, 16, 32, 64].map(f => timingText(r, f));
        o.selfcheck = selfCheck(r);
      }
      out.push(o);
    } catch (e) { out.push({ name: j.name, err: e.message }); }
  }
} else if (cmd === 'sims') {
  const { createSim, rng } = require(path.join(FE16, 'sim16.js'));
  const { loadNetlist16, createNetSim } = require(path.join(FE16, 'netsim16.js'));
  const fmt = o => ['pin', 'irq', 'oe', 'swout', 'ble'].map(k => o[k].join(',')).join(';') + ';' + o.count + '\n';
  for (const j of jobs) {
    const words = JSON.parse(fs.readFileSync(j.bitstream, 'utf8')).bitstream.map(x => parseInt(x, 16));
    const nl = loadNetlist16(JSON.parse(fs.readFileSync(j.synth, 'utf8')), 'main', j.device);
    const keys = [...new Set(nl.inputs.map(i => i.key))];
    const sims = [createSim(words), createSim(words, { counter: 'stop-first' }), createSim(words, { counter: 'async-reset' }), createNetSim(nl)];
    const h = sims.map(() => crypto.createHash('md5'));
    const rnd = rng(j.seed), P = [0.02, 0.5, 0.98], prob = {};
    for (let t = 0; t < j.cycles; t++) {
      if (t % 64 === 0) for (const k of keys) prob[k] = P[Math.floor(rnd() * 3)];
      const raw = {}; for (const k of keys) raw[k] = rnd() < prob[k] ? 1 : 0;
      const f = k => raw[k] || 0;
      sims.forEach((s, i) => h[i].update(fmt(s.step(f))));
    }
    out.push({ name: j.name, h: h.map(x => x.digest('hex')), errors: sims.slice(0, 3).map(s => [...s.errors]) });
  }
} else if (cmd === 'v8sort') {   // [...Array(n).keys()].sort(() => R() - 0.5): result and the generator state after
  function rng(seed) { let s = seed >>> 0 || 1; return () => { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; }; }
  for (const j of jobs) { const R = rng(j.seed); const a = [...Array(j.n).keys()].sort(() => R() - 0.5); out.push({ name: j.name, a, next: R() }); }
} else if (cmd === 'q35timing') {
  const FE = path.join(FE16, '..', 'frontend');
  const { build } = require(path.join(FE, 'run.js'));
  const T = require(path.join(FE, 'timing.js'));
  for (const j of jobs) {
    try {
      const r = build(JSON.parse(fs.readFileSync(j.synth, 'utf8')), {});
      const t = T.analyze(r);
      const idx = new Map(r.pk.bles.map((b, i) => [b, i]));
      out.push({ name: j.name, t, report: T.report(t), words: r.words,
        pk: { bles: r.pk.bles.map(b => ({ name: b.name, ff: b.ff, inputs: b.inputs, out: b.out })),
              bleByNet: [...r.pk.bleByNet].map(([n, b]) => [n, idx.get(b)]),
              slotNets: [...r.pk.slotNets].map(([n, i]) => [n, { port: i.port, mode: i.mode, net: i.net }]) },
        nl: { inputs: r.nl.inputs.map(i => ({ net: i.net, mode: i.mode, port: i.port })) } });
    } catch (e) { out.push({ name: j.name, err: e.message }); }
  }
}
fs.writeFileSync(outFile, JSON.stringify({ ms: Date.now() - t0, out }));
"""


def _read_json(p):
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def node(args, cwd=None, env=None):
    e = dict(os.environ)
    e.update(env or {})
    p = subprocess.run([NODE18] + args, cwd=cwd, capture_output=True, text=True, encoding='utf-8', env=e)
    return p.returncode, p.stdout, p.stderr


def js_driver(cmd, jobs):
    os.makedirs(SCRATCH, exist_ok=True)
    drv = os.path.join(SCRATCH, 'equiv_driver.js')
    with open(drv, 'w', encoding='utf-8') as fh:
        fh.write(JS)
    jf, of = os.path.join(SCRATCH, f'jobs-{cmd}.json'), os.path.join(SCRATCH, f'out-{cmd}.json')
    with open(jf, 'w', encoding='utf-8') as fh:
        json.dump(jobs, fh)
    rc, so, se = node([drv, cmd, jf, of], env={'FE16': FE16})
    if rc:
        raise RuntimeError(f'JS driver failed: {se}')
    res = _read_json(of)
    return res['ms'], {o['name']: o for o in res['out']}


def sample_jobs(device):
    d, jobs = SAMPLES[device], []
    for n in sorted(os.listdir(d)):
        sj, bj = os.path.join(d, n, 'build', 'synth.json'), os.path.join(d, n, 'build', 'bitstream.json')
        if os.path.exists(sj) and os.path.exists(bj):
            jobs.append({'name': n, 'synth': sj, 'bitstream': bj, 'device': _read_json(bj).get('clb'), 'seed': 1})
    return jobs


RESULTS = []


def result(name, ok, total, note=''):
    RESULTS.append((name, ok, total, note))
    print(f"  {'OK  ' if ok == total else 'FAIL'} {name}: {ok}/{total}{'  ' + note if note else ''}", flush=True)


# ---------------------------------------------------------------- sections
def sec_v8sort():
    from openclb.util import Rng
    from openclb.pic16._js import v8_sort
    jobs = [{'name': f'{n}/{s}', 'n': n, 'seed': s} for n in (0, 1, 2, 3, 5, 8, 13, 16, 31, 63) for s in range(1, 300)]
    _, ref = js_driver('v8sort', jobs)
    ok = 0
    for j in jobs:
        R = Rng(j['seed'])
        a = v8_sort(list(range(j['n'])), lambda x, y: R() - 0.5)
        ok += a == ref[j['name']]['a'] and R() == ref[j['name']]['next']
    result('V8 Array.sort with a random comparator (same order and draws)', ok, len(jobs))


def sec_assemble():
    for dev, d in SAMPLES.items():
        ok, lines = P_asm.verify(d)
        rc, so, se = node([os.path.join(CLBRE, 'tools', 'assemble16.js'), '--verify', d])
        same_text = so == '\n'.join(lines) + '\n'
        m = re.search(r'(\d+)/(\d+) samples', lines[-1] if ok else '\n'.join(lines))
        result(f'assemble16 --verify {dev}', int(m[1]), int(m[2]), 'report text == JS' if same_text else 'REPORT TEXT DIFFERS')
        if not same_text:
            RESULTS.append(('assemble report text', 0, 1, dev))


def _py_place(j):
    try:
        r = P_build.build(_read_json(j['synth']), device=j['device'], seed=j['seed'])
        return r, {'fasm': r['fasm'], 'words': r['words'], 'repairs': r['repairs'], 'attempt': r['attempt'],
                   'clkdiv': r['clkdiv'], 'oe': r['oe'], 'trig': r['trig'],
                   'periph': [{k: v for k, v in p.items()} for p in r['periph']], 'nbles': len(r['pk']['bles']),
                   'device': r['device']}
    except Exception as e:  # noqa: BLE001
        return None, {'err': str(e)}


def _py_extras(r, j):
    P_build.write_outputs(r, j['pyoutdir'], os.path.basename(j['synth']))
    files = {}
    for f in ('out.fasm', 'bitstream.json', 'bitstream.S', 'clb_output_mappings.h'):
        with open(os.path.join(j['pyoutdir'], f), encoding='utf-8', newline='') as fh:
            files[f] = fh.read()
    return {'files': files, 'timing': [P_build.timing_text(r, f) for f in (None, 4, 16, 32, 64)],
            'selfcheck': P_build.self_check(r)}


PLACE_KEYS = ['fasm', 'words', 'repairs', 'attempt', 'clkdiv', 'oe', 'trig', 'periph', 'nbles', 'device']


def compare_place(label, jobs, extra=False):
    """extra: also the written files (out.fasm, bitstream.json, bitstream.S, clb_output_mappings.h), timing_text with
    several --fclb values and self_check (5000 cycles), against run16.js writeOutputs / timingText / selfCheck"""
    if extra:
        for j in jobs:
            safe = re.sub(r'[^\w.-]', '_', j['name'])
            j['outdir'], j['pyoutdir'] = os.path.join(SCRATCH, 'out-js', safe), os.path.join(SCRATCH, 'out-py', safe)
    ms, ref = js_driver('place', jobs)
    t0, tx = time.time(), 0.0
    same, same_x, notes = 0, 0, []
    for j in jobs:
        js = ref[j['name']]
        r, py = _py_place(j)
        keys = ['err'] if 'err' in js or 'err' in py else PLACE_KEYS
        diff = [k for k in keys if js.get(k) != py.get(k)]
        if diff:
            notes.append(f"{j['name']}: {diff} js={js.get('err')} py={py.get('err')}")
        else:
            same += 1
        if extra:
            t1 = time.time()
            if r is None:
                same_x += 1 if 'err' in js else 0
            else:
                x = _py_extras(r, j)
                dx = [k for k in ('files', 'timing', 'selfcheck') if js.get(k) != x[k]]
                if dx:
                    notes.append(f"{j['name']}: outputs differ: {dx}")
                else:
                    same_x += 1
            tx += time.time() - t1
    pys = time.time() - t0 - tx
    result(f'placement {label}', same, len(jobs),
           f"JS {ms / 1000:.1f} s{' (incl. outputs, timing, self-check)' if extra else ''}, Python {pys:.1f} s")
    if extra:
        result(f'  written files + timing_text + self_check, {label}', same_x, len(jobs))
    for n in notes:
        print('     ', n)
    return ms / 1000, pys


def sec_place():
    for dev in SAMPLES:
        compare_place(f'{dev} vendor netlists (identical FASM + words)', sample_jobs(dev), extra=True)


def sec_firmware():
    jobs = []
    for dev, root in FIRMWARE.items():
        for proj in sorted(os.listdir(root)):
            pd = os.path.join(root, proj)
            if not (proj.startswith('clb-') and proj.endswith('-test')) or not os.path.isdir(pd):
                continue
            for g in sorted(os.listdir(pd)):
                sj = os.path.join(pd, g, 'synth.json')
                if g.startswith('gen') and os.path.exists(sj):
                    bj = os.path.join(pd, g, 'bitstream.json')
                    d = _read_json(bj).get('clb', dev) if os.path.exists(bj) else dev
                    jobs.append({'name': f'{os.path.basename(root)}/{proj}/{g}', 'synth': sj, 'device': d, 'seed': 1})
    compare_place('firmware gen*/synth.json', jobs, extra=True)


def _fmt_out(o):
    return ';'.join(','.join(str(v) for v in o[k]) for k in ('pin', 'irq', 'oe', 'swout', 'ble')) + ';' + str(o['count']) + '\n'


def sec_sims(cycles=3000, seed=12345):
    for dev in SAMPLES:
        jobs = [dict(j, cycles=cycles, seed=seed) for j in sample_jobs(dev)]
        _, ref = js_driver('sims', jobs)
        same, notes = 0, []
        for j in jobs:
            words = [int(x, 16) for x in _read_json(j['bitstream'])['bitstream']]
            nl = loadNetlist16(_read_json(j['synth']), 'main', j['device'])
            keys = list(dict.fromkeys(i['key'] for i in nl['inputs']))
            sims = [createSim(words), createSim(words, counter='stop-first'), createSim(words, counter='async-reset'),
                    createNetSim(nl)]
            h = [hashlib.md5() for _ in sims]
            rnd, P, prob = rng(seed), [0.02, 0.5, 0.98], {}
            for t in range(cycles):
                if t % 64 == 0:
                    for k in keys:
                        prob[k] = P[int(rnd() * 3)]
                raw = {k: (1 if rnd() < prob[k] else 0) for k in keys}

                def f(k, raw=raw):
                    return raw.get(k, 0)
                for i, s in enumerate(sims):
                    h[i].update(_fmt_out(s.step(f)).encode())
            hp, errs = [x.hexdigest() for x in h], [list(s.errors) for s in sims[:3]]
            r = ref[j['name']]
            if hp == r['h'] and errs == r['errors']:
                same += 1
            else:
                notes.append(f"{j['name']}: same per sim {[a == b for a, b in zip(hp, r['h'])]} errors {errs} vs {r['errors']}")
        result(f'sim16 x3 counter models + netsim16, {dev}, {cycles} cycles', same, len(jobs))
        for n in notes:
            print('     ', n)


def _collect(fn, *a, **kw):
    lines = []
    r = fn(*a, log=lines.append, **kw)
    return r, '\n'.join(lines) + '\n'


def sec_check16():
    for dev, d in SAMPLES.items():
        (p, t), text = _collect(P_check.check_samples, d)
        rc, so, se = node([os.path.join(FE16, 'check16.js'), d])
        result(f'check16 {dev}', p, t, 'report text == JS' if so == text else 'REPORT TEXT DIFFERS')
        if so != text:
            RESULTS.append(('check16 report text', 0, 1, dev))
        # --dump of every sample, --compare of each vendor bitstream against its own sample (2000 cycles)
        same_d = same_c = n = 0
        for j in sample_jobs(dev):
            n += 1
            sd = os.path.dirname(os.path.dirname(j['synth']))
            rc, so, se = node([os.path.join(FE16, 'check16.js'), '--dump', sd])
            same_d += so == '\n'.join(P_check.dump(P_check.readWords(j['bitstream']))) + '\n'
            rc, so, se = node([os.path.join(FE16, 'check16.js'), '--compare', j['bitstream'], sd, '--cycles', '2000'])
            same_c += so == P_check.compareFile(j['bitstream'], sd, 2000) + '\n'
        result(f'check16 --dump {dev} (same text)', same_d, n)
        result(f'check16 --compare {dev} (same text)', same_c, n)
    # --mutate (every bit flipped; slow): a few PIC16F131xx samples (the JS --mutate reads only samples-16f13145)
    names = ['A01-wire', 'A13-dff', 'C08-count-stopreset']
    names = [x for x in names if os.path.isdir(os.path.join(SAMPLES['pic16f131xx'], x))]
    if names:
        rc, so, se = node([os.path.join(FE16, 'check16.js'), '--mutate'] + names + ['--cycles', '100'])
        py = []
        for x in names:
            r = P_check.mutate(os.path.join(SAMPLES['pic16f131xx'], x), 100)
            py.append(f"{x.ljust(28)} caught {str(r['caught']).rjust(4)} flips; unnoticed in used fields: "
                      f"{len(r['missedUsed'])}" + ('  ' + ' '.join(r['missedUsed'][:40]) if r['missedUsed'] else ''))
        result(f"check16 --mutate {', '.join(names)} (100 cycles, same text)", 1 if so == '\n'.join(py) + '\n' else 0, 1)


def sec_selftest():
    strip = lambda s: re.sub(r' \d+ms', ' #ms', s)  # noqa: E731
    for dev, d in SAMPLES.items():
        (p, t), text = _collect(P_build.selftest, d)
        rc, so, se = node([os.path.join(FE16, 'run16.js'), '--selftest', d])
        same = strip(so) == strip(text)
        result(f'run16 --selftest {dev}', p, t, 'report text == JS (timings stripped)' if same else 'REPORT TEXT DIFFERS')
        if not same:
            RESULTS.append(('run16 selftest report text', 0, 1, dev))


def sec_timing():
    d = SAMPLES['pic16f131xx']
    stats, text = _collect(P_timing.selftest, d)
    rc, so, se = node([os.path.join(FE16, 'timing16.js'), '--selftest', d])
    vb, op = stats['vendor_bitstream'], stats['our_placement']
    note = (f"vendor bitstream {vb[0]:.2f}/{vb[1]:.2f}/{vb[2]:.2f}, our placement {op[0]:.2f}/{op[1]:.2f}/{op[2]:.2f}; "
            + ('report text == JS' if so == text else 'REPORT TEXT DIFFERS'))
    result('timing16 --selftest pic16f131xx', 1 if so == text else 0, 1, note)
    # the JS selftest places without --device, so on the PIC16F132xx samples it stops at the first PIC16F132xx-only
    # source; the Python must stop with the same message
    d2 = SAMPLES['pic16f132xx']
    rc, so, se = node([os.path.join(FE16, 'timing16.js'), '--selftest', d2])
    js_err = next((l for l in se.splitlines() if l.startswith('Error: ')), '')[7:]
    try:
        _collect(P_timing.selftest, d2)
        py_err = ''
    except Exception as e:  # noqa: BLE001
        py_err = str(e)
    result('timing16 --selftest pic16f132xx (both stop with the same error)', 1 if rc and js_err == py_err else 0, 1,
           f'"{py_err}"')
    (ok, tot), text = _collect(P_timing.measured_check)
    rc, so, se = node([os.path.join(FE16, 'timing16.js'), '--measured-check'])
    result('timing16 --measured-check', ok if so == text else 0, tot, 'report text == JS' if so == text else 'REPORT TEXT DIFFERS')
    (ok, tot), text = _collect(Q_timing.measured_check)
    rc, so, se = node([os.path.join(CLBRE, 'frontend', 'timing.js'), '--measured-check'])
    result('Q35 timing.js --measured-check', ok if so == text else 0, tot, 'report text == JS' if so == text else 'REPORT TEXT DIFFERS')
    for dev, dd in SAMPLES.items():
        _, text = _collect(P_timing.calibrate, dd)
        rc, so, se = node([os.path.join(FE16, 'timing16.js'), '--calibrate', dd])
        result(f'timing16 --calibrate {dev} (same text)', 1 if so == text else 0, 1)


def _pk_from_dump(dmp):
    bles = [dict(b) for b in dmp['pk']['bles']]
    pk = {'bles': bles, 'bleByNet': {n: bles[i] for n, i in dmp['pk']['bleByNet']},
          'slotNets': {n: i for n, i in dmp['pk']['slotNets']}}
    return {'pk': pk, 'nl': dmp['nl']}


def _same_t(a, b):
    return all(a[k]['ns'] == b[k]['ns'] and a[k]['mhz'] == b[k]['mhz'] and a[k]['path'] == b[k]['path']
               and a[k]['levels'] == b[k]['levels'] for k in ('vendor', 'measured'))


def sec_q35timing():
    jobs = []
    for n in sorted(os.listdir(Q35_SAMPLES)):
        sj = os.path.join(Q35_SAMPLES, n, 'build', 'synth.json')
        if os.path.exists(sj):
            jobs.append({'name': n, 'synth': sj})
    _, ref = js_driver('q35timing', jobs)
    ok_dump = ok_build = n_build = 0
    notes = []
    try:
        from openclb.q35.build import build as q35_build
    except Exception as e:  # noqa: BLE001
        q35_build = None
        notes.append(f'Python Q35 build not importable: {e}')
    total = 0
    for j in jobs:
        js = ref[j['name']]
        if 'err' in js:
            continue
        total += 1
        t = Q_timing.analyze(_pk_from_dump(js))
        if _same_t(t, js['t']) and Q_timing.report(t) == js['report']:
            ok_dump += 1
        else:
            notes.append(f"{j['name']}: dumped pack: {t} vs {js['t']}")
        if q35_build:
            try:
                r = q35_build(_read_json(j['synth']), {})
            except Exception as e:  # noqa: BLE001
                notes.append(f"{j['name']}: Python Q35 build failed: {e}")
                continue
            if r['words'] != js['words']:
                continue   # a different placement: not comparable
            n_build += 1
            t2 = Q_timing.analyze(r)
            if _same_t(t2, js['t']) and Q_timing.report(t2) == js['report']:
                ok_build += 1
            else:
                notes.append(f"{j['name']}: Python Q35 build: {t2} vs {js['t']}")
    result('Q35 timing analyze on the JS pack (dumped)', ok_dump, total)
    if q35_build:
        result('Q35 timing analyze on the Python Q35 build (designs whose words equal the JS build)', ok_build, n_build,
               f'{n_build}/{total} Python Q35 builds reproduce the JS words')
    for n in notes:
        print('     ', n)


def sec_synth():
    for dev, d in SAMPLES.items():
        t0 = time.time()
        (p, t), text = _collect(P_build.synth_selftest, d)
        result(f'synth16 --selftest via openclb.yosys {dev}', p, t, f'{time.time() - t0:.0f} s')
        for l in text.splitlines():
            if l.startswith('FAIL'):
                print('     ', l)


def sec_speed():
    js, py = compare_place('speed run, pic16f131xx (59 samples)', sample_jobs('pic16f131xx'))
    print(f'  speed: JS {js:.2f} s, Python {py:.2f} s, ratio {py / js:.1f}x')


SECTIONS = {'v8sort': sec_v8sort, 'assemble': sec_assemble, 'place': sec_place, 'firmware': sec_firmware, 'sims': sec_sims,
            'check16': sec_check16, 'selftest': sec_selftest, 'timing': sec_timing, 'q35timing': sec_q35timing,
            'synth': sec_synth, 'speed': sec_speed}


def main(argv):
    names = argv or [s for s in SECTIONS if s != 'speed']
    for n in names:
        print(f'[{n}]', flush=True)
        SECTIONS[n]()
    bad = [r for r in RESULTS if r[1] != r[2]]
    print(f"\n{len(RESULTS) - len(bad)}/{len(RESULTS)} checks passed" + (': FAILED ' + ', '.join(r[0] for r in bad) if bad else ''))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
