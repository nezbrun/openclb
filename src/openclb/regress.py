"""Regression commands: Python equivalents of the JavaScript regressions in clb-re (no Node.js needed).

  python -m openclb.regress [--clb-re DIR] <command> [args]

  PIC18-Q35                                       JS original (in clb-re)
    assemble --verify [samplesDir]                node tools/assemble.js --verify
    run --selftest [samplesDir]                   node frontend/run.js --selftest
    threeway [namePrefix]                         node frontend/threeway.js
    synth --selftest                              node frontend/synth.mjs --selftest   (behavioural, see below)
    timing --measured-check                       node frontend/timing.js --measured-check
  PIC16F131xx / PIC16F132xx (samplesDir default: clb-re/samples-16f13145/unzipped)
    assemble16 --verify [samplesDir]              node tools/assemble16.js --verify
    check16 [samplesDir] [--cycles N] [--only X]  node frontend16/check16.js ...
    check16 --dump <bitstream.json | .S | sample dir>
    check16 --compare <bitstream> <sample dir> [--cycles N]
    check16 --mutate [sample ...] [--cycles N]
    run16 --selftest [samplesDir]                 node frontend16/run16.js --selftest
    synth16 --selftest [samplesDir]               node frontend16/synth16.mjs --selftest   (behavioural)
    timing16 --selftest | --measured-check | --calibrate [samplesDir]
  all                                             every default regression above (not --mutate / --dump / --compare)

samplesDir for the Q35 commands is the folder that holds `unzipped` (default clb-re/samples), as in the JS.
clb-re is found from --clb-re, else the environment variable CLB_RE, else the author's checkout if it exists.
The reports are the JS tools' text (timings differ). synth / synth16 use openclb.yosys (Yosys 0.71 from pip), whose
netlists differ from the npm Yosys build the JS uses, so only the PASS/FAIL per design and the totals are comparable.
Exit status 1 if any check fails.
"""
import json
import os
import re
import sys
import time

DEFAULT_CLB_RE = r'C:\Users\howar\OneDrive\myprojectsshare\VSCode\MPLAB\18f56q35-001-clb\clb-re'


class RegressError(Exception):
    pass


def clb_re_dir(arg=None):
    """the clb-re folder: arg, else $CLB_RE, else DEFAULT_CLB_RE if it exists"""
    d = arg or os.environ.get('CLB_RE')
    if d:
        return os.path.abspath(d)
    if os.path.isdir(DEFAULT_CLB_RE):
        return DEFAULT_CLB_RE
    raise RegressError('clb-re folder not found: give --clb-re DIR or set CLB_RE')


def _read_json(p):
    with open(p, encoding='utf-8') as fh:
        return json.loads(fh.read().lstrip('\ufeff'))


def _read_text(p):
    with open(p, encoding='utf-8', newline='') as fh:
        return fh.read()


def _unique(xs):
    return list(dict.fromkeys(xs))


# ------------------------------------------------------------------------------------------------- PIC18-Q35
def q35_sample_dirs(root, require=('build/synth.json', 'build/bitstream.json'), unique=True):
    """[(design name, dir)] in the order of the JS selftests (sorted dir names; first dir per design name if unique)"""
    seen, out = set(), []
    for d in sorted(os.listdir(root)):
        full = os.path.join(root, d)
        if not all(os.path.exists(os.path.join(full, *r.split('/'))) for r in require):
            continue
        name = _read_json(os.path.join(full, 'input', 'design.clb'))['name']
        if unique and name in seen:
            continue
        seen.add(name)
        out.append((name, full))
    return out


def q35_vendor_words(d):
    return [int(x, 16) for x in _read_json(os.path.join(d, 'build', 'bitstream.json'))['bitstream']]


def q35_assemble_verify(samples_dir, log=print):
    """assemble.js --verify: every sample's out.fasm == its vendor bitstream. samples_dir holds `unzipped`.
    Returns (exact, total)."""
    from .q35.assemble import assemble, N_WORDS
    exact = total = 0
    unk = {}

    def h(v):
        return format(v, '04x')

    def where(i):
        return f'IN{i}' if i < 32 else f'HDR{i - 32}' if i < 34 else f'R{(i - 34) // 24}.U{str((i - 34) % 24).zfill(2)}'
    for name, d in q35_sample_dirs(os.path.join(samples_dir, 'unzipped'), ('build/out.fasm', 'build/bitstream.json')):
        total += 1
        ref = q35_vendor_words(d)
        a = assemble(_read_text(os.path.join(d, 'build', 'out.fasm')))
        words, unhandled = a['words'], a['unhandled']
        for u in unhandled:
            k = re.sub(r'[0-9]+', '#', u)
            unk[k] = unk.get(k, 0) + 1
        diffs = [i for i in range(N_WORDS) if words[i] != (ref[i] if i < len(ref) else None)]
        if not diffs:
            exact += 1
        detail = '; '.join(f'W{i}({where(i)}) got {h(words[i])} want {h(ref[i])}' for i in diffs[:6])
        log(f"{'DIFF ' if diffs else 'EXACT'} {name.ljust(20)} {detail}{f'  [{len(unhandled)} unhandled]' if unhandled else ''}")
    log(f'\n{exact}/{total} samples reproduced bit-for-bit.')
    if unk:
        log('Unhandled FASM line patterns:')
        for k, n in unk.items():
            log(f'  {n}x {k}')
    return exact, total


def q35_run_selftest(samples_dir, log=print):
    """run.js --selftest: place & route each sample's build/synth.json, assemble, and simulate our bitstream against
    the vendor bitstream (3000 random cycles, seed 12345). samples_dir holds `unzipped`. Returns (passed, total)."""
    from .q35.build import build
    from .q35.sim import compare
    ok_n = total = 0
    for name, d in q35_sample_dirs(os.path.join(samples_dir, 'unzipped')):
        total += 1
        t0 = time.perf_counter()
        try:
            r = build(_read_json(os.path.join(d, 'build', 'synth.json')), {})
            vendor = q35_vendor_words(d)
            outputs = [o['target'] for o in r['nl']['outputs']]
            sources = _unique(i['src'] for i in r['nl']['inputs'])
            c = compare(r['words'], vendor, outputs, sources, 3000, 12345)
            errs = ['ours: ' + e for e in c['errorsA']] + ['vendor: ' + e for e in c['errorsB']]
            ok = c['ok'] and not errs
            ok_n += ok
            ms = int((time.perf_counter() - t0) * 1000)
            line = (f"{'PASS' if ok else 'FAIL'} {name.ljust(20)} BLEs={str(len(r['pk']['bles'])).rjust(3)} "
                    f"route-iters={str(r['rt']['iter']).rjust(2)} attempt={r['attempt']} {ms}ms"
                    + ('' if c['ok'] else f"  mismatch at cycle {c['cycle']} on {c['output']['kind']}{c['output']['index']}: "
                                          f"ours={c['a']} vendor={c['b']}")
                    + ('  ' + '; '.join(errs) if errs else ''))
        except Exception as e:  # noqa: BLE001 (reported per design, as the JS does)
            line = f'FAIL {name.ljust(20)} {e}'
        log(line)
    log(f'\n{ok_n}/{total} designs: our bitstream behaves identically to the vendor bitstream.')
    return ok_n, total


def q35_threeway(samples_root, only=None, log=print):
    """threeway.js: golden netlist vs our bitstream vs the vendor bitstream (seed 99, up to 3000 cycles).
    samples_root is the `unzipped` folder. Returns (designs where ours == golden, total)."""
    from .q35.pnr import placeAndRoute, loadNetlist
    from .q35.assemble import assemble
    from .q35.sim import createSim, observables, xorshift_bits
    from .q35.netsim import createNetSim
    good = total = 0
    for name, d in q35_sample_dirs(samples_root):
        if only and not name.startswith(only):
            continue
        total += 1
        json_ = _read_json(os.path.join(d, 'build', 'synth.json'))
        nl = loadNetlist(json_)
        ours = assemble(placeAndRoute(json_, {})['fasm'])['words']
        vendor = q35_vendor_words(d)
        g, so, sv = createNetSim(loadNetlist(json_)), createSim(ours), createSim(vendor)
        sources = _unique(i['src'] for i in nl['inputs'])
        outs = observables([o['target'] for o in nl['outputs']])
        rnd = xorshift_bits(99)
        badO = badV = None
        t = 0
        while t < 3000 and not (badO and badV):
            raw = {}
            for x in sources:
                raw[x] = rnd()

            def f(x, raw=raw):
                return raw.get(x) or 0
            og, oo, ov = g.step(f), so.step(f), sv.step(f)
            for o in outs:
                k, i = o['kind'], o['index']
                if not badO and oo[k][i] != og[k][i]:
                    badO = f'cycle {t} {k}{i}'
                if not badV and ov[k][i] != og[k][i]:
                    badV = f'cycle {t} {k}{i}'
            t += 1
        log(f"{name.ljust(20)} ours vs golden: {badO or 'OK'}   vendor vs golden: {badV or 'OK'}")
        good += not badO
    return good, total


def _count_bles(w):
    return sum(1 for r in range(16) for c in range(8) if w[34 + 24 * r + 2 + c])


def q35_synth_selftest(samples_root, log=print):
    """synth.mjs --selftest: re-synthesize every sample from input/*.v with openclb.yosys, build, and compare with the
    vendor bitstream in simulation (seed 777). samples_root is the `unzipped` folder. Returns (passed, total)."""
    from .yosys import synthesize
    from .q35.build import build
    from .q35.sim import compare
    ok_n = total = 0
    for name, d in q35_sample_dirs(samples_root, require=('build/bitstream.json', 'input/main.v')):
        total += 1
        in_dir = os.path.join(d, 'input')
        try:
            files = {f: _read_text(os.path.join(in_dir, f)) for f in os.listdir(in_dir) if f.endswith('.v')}
            t0 = time.perf_counter()
            json_, _log = synthesize(files)
            t1 = time.perf_counter()
            r = build(json_, {})
            vendor = q35_vendor_words(d)
            c = compare(r['words'], vendor, [o['target'] for o in r['nl']['outputs']],
                        _unique(i['src'] for i in r['nl']['inputs']), 3000, 777)
            errs = c['errorsA'] + c['errorsB']
            ok = c['ok'] and not errs
            ok_n += ok
            log(f"{'PASS' if ok else 'FAIL'} {name.ljust(20)} BLEs={str(len(r['pk']['bles'])).rjust(3)} "
                f"(vendor {_count_bles(vendor)}) yosys {int((t1 - t0) * 1000)}ms p&r {int((time.perf_counter() - t1) * 1000)}ms"
                + ('' if c['ok'] else f"  mismatch cycle {c['cycle']} {c['output']['kind']}{c['output']['index']}")
                + ('  ' + '; '.join(errs) if errs else ''))
        except Exception as e:  # noqa: BLE001
            log(f"FAIL {name.ljust(20)} {str(e).splitlines()[0] if str(e) else type(e).__name__}")
    log(f'\n{ok_n}/{total} designs: Verilog -> offline bitstream behaves identically to the vendor bitstream.')
    return ok_n, total


# ------------------------------------------------------------------------------------------------- PIC16
def _positional(args):
    """JS: args.filter((a, i) => !a.startsWith('--') && !(i > 0 && args[i - 1].startsWith('--')))"""
    return [a for i, a in enumerate(args) if not a.startswith('--') and not (i > 0 and args[i - 1].startswith('--'))]


def _opt(args, name, default):
    return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else default


def _num(s):
    """JS +s for the --cycles option"""
    try:
        v = float(s)
    except (TypeError, ValueError):
        raise RegressError(f'not a number: {s!r}')
    return int(v) if v.is_integer() else v


def check16_cmd(args, re_dir, log=print):
    """check16.js command line. Returns the exit status."""
    from .pic16 import check as C
    default = os.path.join(re_dir, 'samples-16f13145', 'unzipped') if re_dir else None
    if args and args[0] == '--mutate':
        cycles = _num(_opt(args, '--cycles', 400))
        if not re_dir:
            raise RegressError('--mutate needs the clb-re folder (--clb-re DIR or CLB_RE)')
        rest = args[1:]
        names = [a for i, a in enumerate(rest) if not a.startswith('--') and not (i > 0 and rest[i - 1].startswith('--'))]
        for n in names or sorted(os.listdir(default)):
            r = C.mutate(os.path.join(default, n), cycles)
            log(f"{n.ljust(28)} caught {str(r['caught']).rjust(4)} flips; unnoticed in used fields: {len(r['missedUsed'])}"
                + ('  ' + ' '.join(r['missedUsed'][:40]) if r['missedUsed'] else ''))
        return 0
    if args and args[0] == '--compare':
        if len(args) < 3:
            raise RegressError('usage: check16 --compare <bitstream.json | .S> <sample dir> [--cycles N]')
        s = C.compareFile(os.path.abspath(args[1]), os.path.abspath(args[2]), _num(_opt(args, '--cycles', 20000)))
        log(s)
        return 0 if s.startswith('SAME BEHAVIOUR') else 1
    if args and args[0] == '--dump':
        if len(args) < 2:
            raise RegressError('usage: check16 --dump <bitstream.json | .S | sample dir>')
        f = os.path.abspath(args[1])
        if os.path.isdir(f):
            f = (os.path.join(f, 'build', 'bitstream.json') if os.path.exists(os.path.join(f, 'build'))
                 else os.path.join(f, 'bitstream.json'))
        for line in C.dump(C.readWords(f)):
            log(line)
        return 0
    pos = _positional(args)
    d = os.path.abspath(pos[0]) if pos else default
    if not d:
        raise RegressError('give a samples folder, --clb-re DIR or set CLB_RE')
    only = _opt(args, '--only', '')
    p, t = C.check_samples(d, _num(_opt(args, '--cycles', 3000)), only, log=log)
    return 0 if p == t else 1


def _pic16_dir(args, re_dir, i=1):
    if len(args) > i and args[i]:
        return os.path.abspath(args[i])
    if not re_dir:
        raise RegressError('give a samples folder, --clb-re DIR or set CLB_RE')
    return os.path.join(re_dir, 'samples-16f13145', 'unzipped')


def timing16_cmd(args, re_dir, log=print):
    from .pic16 import timing as T
    cmd = args[0] if args else None
    if cmd == '--measured-check':
        ok, tot = T.measured_check(log=log)
        return 0 if ok == tot else 1
    if cmd == '--calibrate':
        T.calibrate(_pic16_dir(args, re_dir), log=log)
        return 0
    if cmd == '--selftest':
        T.selftest(_pic16_dir(args, re_dir), log=log)
        return 0
    raise RegressError('usage: timing16 --calibrate [samplesDir] | --selftest [samplesDir] | --measured-check')


# ------------------------------------------------------------------------------------------------- command line
def _need(args, flag, usage):
    if not args or args[0] != flag:
        raise RegressError(f'usage: {usage}')


def _q35_samples(args, re_dir):
    """run.js / assemble.js: path.resolve(args[1] || clb-re/samples) (the folder that holds `unzipped`)"""
    if len(args) > 1 and args[1]:
        return os.path.abspath(args[1])
    return os.path.join(clb_re_dir(re_dir), 'samples')


def run_command(cmd, args, re_dir=None, log=print):
    """Run one regression command. Returns the exit status (0 = pass)."""
    if cmd == 'assemble':
        _need(args, '--verify', 'assemble --verify [samplesDir]')
        e, t = q35_assemble_verify(_q35_samples(args, re_dir), log)
        return 0 if e == t else 1
    if cmd == 'run':
        _need(args, '--selftest', 'run --selftest [samplesDir]')
        p, t = q35_run_selftest(_q35_samples(args, re_dir), log)
        return 0 if p == t else 1
    if cmd == 'threeway':
        g, t = q35_threeway(os.path.join(clb_re_dir(re_dir), 'samples', 'unzipped'), args[0] if args else None, log)
        return 0 if g == t else 1
    if cmd == 'synth':
        _need(args, '--selftest', 'synth --selftest')
        p, t = q35_synth_selftest(os.path.join(clb_re_dir(re_dir), 'samples', 'unzipped'), log)
        return 0 if p == t else 1
    if cmd == 'timing':
        _need(args, '--measured-check', 'timing --measured-check')
        from .q35 import timing as QT
        ok, tot = QT.measured_check(log=log)
        return 0 if ok == tot else 1
    pic16_re = None
    try:
        pic16_re = clb_re_dir(re_dir)
    except RegressError:
        pass
    if cmd == 'assemble16':
        _need(args, '--verify', 'assemble16 --verify [samplesDir]')
        from .pic16.assemble import verify
        ok, lines = verify(_pic16_dir(args, pic16_re))
        for line in lines:
            log(line)
        return 0 if ok else 1
    if cmd == 'check16':
        return check16_cmd(args, pic16_re, log)
    if cmd == 'run16':
        _need(args, '--selftest', 'run16 --selftest [samplesDir]')
        from .pic16.build import selftest
        p, t = selftest(_pic16_dir(args, pic16_re), log=log)
        return 0 if p == t else 1
    if cmd == 'synth16':
        _need(args, '--selftest', 'synth16 --selftest [samplesDir]')
        from .pic16.build import synth_selftest
        p, t = synth_selftest(_pic16_dir(args, pic16_re), log=log)
        return 0 if p == t else 1
    if cmd == 'timing16':
        return timing16_cmd(args, pic16_re, log)
    if cmd == 'all':
        return run_all(re_dir, log)
    raise RegressError(f'unknown command {cmd!r} (see python -m openclb.regress --help)')


ALL = [('assemble', ['--verify']), ('run', ['--selftest']), ('threeway', []), ('synth', ['--selftest']),
       ('timing', ['--measured-check']),
       ('assemble16', ['--verify']), ('check16', []), ('run16', ['--selftest']), ('synth16', ['--selftest']),
       ('timing16', ['--selftest']), ('timing16', ['--measured-check']), ('timing16', ['--calibrate'])]


def run_all(re_dir=None, log=print):
    """every default regression (PIC16 ones on both sample sets); prints a summary. Returns the exit status."""
    d = clb_re_dir(re_dir)
    jobs = []
    for cmd, a in ALL:
        if cmd in ('assemble16', 'check16', 'run16', 'synth16') or a == ['--calibrate']:
            for s in ('samples-16f13145', 'samples-16f13276'):
                jobs.append((cmd, a + [os.path.join(d, s, 'unzipped')]))
        else:
            jobs.append((cmd, a))
    results = []
    for cmd, a in jobs:
        label = ' '.join([cmd] + [os.path.basename(os.path.dirname(x)) if os.path.isabs(x) else x for x in a])
        log(f'==== {label}')
        t0 = time.perf_counter()
        try:
            rc = run_command(cmd, a, d, log)
        except Exception as e:  # noqa: BLE001
            log(f'Error: {e}')
            rc = 1
        results.append((label, rc, time.perf_counter() - t0))
        log('')
    log('==== summary')
    for label, rc, s in results:
        log(f"{'PASS' if rc == 0 else 'FAIL'} {label.ljust(40)} {s:.0f} s")
    bad = sum(1 for _, rc, _ in results if rc)
    log(f'{len(results) - bad}/{len(results)} regressions passed')
    return 1 if bad else 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    re_dir = None
    if '--clb-re' in argv[:1] or (argv and argv[0].startswith('--clb-re=')):
        if argv[0] == '--clb-re':
            if len(argv) < 2:
                print('openclb.regress: error: --clb-re needs a folder', file=sys.stderr)
                return 2
            re_dir, argv = argv[1], argv[2:]
        else:
            re_dir, argv = argv[0].split('=', 1)[1], argv[1:]
    if not argv or argv[0] in ('-h', '--help', 'help'):
        print(__doc__)
        return 0 if argv else 2
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except Exception:  # noqa: BLE001
        pass
    try:
        return run_command(argv[0], argv[1:], re_dir)
    except Exception as e:  # noqa: BLE001 (e.g. timing16 --selftest on the PIC16F132xx samples, as the JS)
        print(f'Error: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
