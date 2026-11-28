"""Shared paths and helpers for the equivalence tests against the original JavaScript tools (clb-re/).

Environment overrides: CLB_RE_DIR (the clb-re folder), CLB_NODE (Node 18+), CLB_WORK (scratch folder for dumps).
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CLB_RE = os.environ.get('CLB_RE_DIR', r'C:\Users\howar\OneDrive\myprojectsshare\VSCode\MPLAB\18f56q35-001-clb\clb-re')
PROJECT = os.path.dirname(CLB_RE)
NODE = os.environ.get('CLB_NODE', r'C:\Users\howar\.mplab\app-finder\apps\node\v18.20.6\node-v18.20.6-win-x64\node.exe')
WORK = os.environ.get('CLB_WORK', os.path.join(os.environ.get('TEMP', '/tmp'), 'openclb-q35-port'))
JSREF = os.path.join(HERE, 'jsref')
SAMPLES = os.path.join(CLB_RE, 'samples', 'unzipped')
FIRMWARE = ['clb-bmc-tx', 'clb-hw-test', 'clb-edge-test']


def read_json(p):
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def read_text(p):
    with open(p, encoding='utf-8', newline='') as fh:
        return fh.read()


def sample_dirs(require=('build/synth.json', 'build/bitstream.json'), unique=True, root=SAMPLES):
    """[(name, dir)] in the order of the JS selftests (sorted dir names; first dir per design name if unique)"""
    seen, out = set(), []
    for d in sorted(os.listdir(root)):
        full = os.path.join(root, d)
        if not all(os.path.exists(os.path.join(full, *r.split('/'))) for r in require):
            continue
        name = read_json(os.path.join(full, 'input', 'design.clb'))['name']
        if unique and name in seen:
            continue
        seen.add(name)
        out.append((name, full))
    return out


def vendor_words(d):
    return [int(x, 16) for x in read_json(os.path.join(d, 'build', 'bitstream.json'))['bitstream']]


def run_node(script, *args):
    os.makedirs(WORK, exist_ok=True)
    env = dict(os.environ, CLB_RE_DIR=CLB_RE)
    r = subprocess.run([NODE, os.path.join(JSREF, script), *args], capture_output=True, text=True, env=env)
    if r.returncode:
        sys.stderr.write(r.stdout + r.stderr)
        raise RuntimeError(f'node {script} failed')
    return r.stdout.strip()


def write_manifest(name, items):
    os.makedirs(WORK, exist_ok=True)
    p = os.path.join(WORK, name)
    with open(p, 'w', encoding='utf-8') as fh:
        json.dump(items, fh)
    return p
