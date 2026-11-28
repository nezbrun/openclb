"""Python versions of the JavaScript Q35 regressions, checked against the JS output.

  python tests/selftest_q35.py [run|threeway|synth] ...   (default: all three)

  run      : = node frontend/run.js --selftest   For every vendor sample: place & route build/synth.json, assemble,
             and simulate our bitstream against the vendor bitstream (3000 random cycles, seed 12345).
  threeway : = node frontend/threeway.js         Golden netlist vs our bitstream vs the vendor bitstream.
  synth    : = node frontend/synth.mjs --selftest  Re-synthesize every sample from input/*.v with openclb.yosys
             (Yosys 0.71 via yowasp-yosys), build, and compare with the vendor bitstream in simulation (seed 777).
             The JS uses the npm Yosys build, whose cell names differ, so this one is behavioural, not bit-for-bit.
The checks themselves live in openclb.regress (python -m openclb.regress run --selftest / threeway / synth --selftest).
For `run` and `threeway` the printed lines (without timings) are also compared with the JS tools' output.
Exit status 0 if all pass.
"""
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _common import CLB_RE, NODE, SAMPLES

from openclb.regress import q35_run_selftest, q35_threeway, q35_synth_selftest

FAILS = []


def _tee():
    lines = []

    def log(s=''):
        print(s)
        lines.append(s)
    return lines, log


def run_selftest():
    lines, log = _tee()
    ok_n, total = q35_run_selftest(os.path.dirname(SAMPLES), log)
    if ok_n != total:
        FAILS.append('run --selftest')
    _vs_js(['frontend/run.js', '--selftest'], lines, 'run.js --selftest')


def threeway():
    lines, log = _tee()
    good, total = q35_threeway(SAMPLES, log=log)
    if good != total:
        FAILS.append('threeway')
    _vs_js(['frontend/threeway.js'], lines, 'threeway.js')


def synth_selftest():
    ok_n, total = q35_synth_selftest(SAMPLES)
    if ok_n != total:
        FAILS.append('synth --selftest')


def _vs_js(args, py_lines, label):
    """compare our printed lines with the JS tool's (timings and the summary line removed)"""
    r = subprocess.run([NODE, *args], cwd=CLB_RE, capture_output=True, text=True)
    strip = lambda s: re.sub(r' \d+ms', '', s).rstrip()  # noqa: E731
    keep = lambda l: l.strip() and not re.match(r'^\d+/\d+ designs', l.strip())  # noqa: E731
    js = [strip(l) for l in r.stdout.splitlines() if keep(l)]
    py = [strip(l) for l in py_lines if keep(l)]
    same = js == py
    print(f"== {label}: Python output {'identical to' if same else 'DIFFERS from'} the JS output ({len(py)} lines)\n")
    if not same:
        for a, b in zip(js, py):
            if a != b:
                print(f'   JS: {a}\n   PY: {b}')
        FAILS.append(f'{label} text')


def main():
    which = sys.argv[1:] or ['run', 'threeway', 'synth']
    for w in which:
        {'run': run_selftest, 'threeway': threeway, 'synth': synth_selftest}[w]()
    print('ALL PASS' if not FAILS else f'FAILED: {FAILS}')
    sys.exit(1 if FAILS else 0)


if __name__ == '__main__':
    main()
