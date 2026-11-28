"""Build the openclb distribution files into dist/:

  openclb-<ver>-py3-none-any.whl     the package (pip install it; pulls yowasp-yosys etc. from PyPI)
  openclb-<ver>-offline.zip          the wheel plus every dependency wheel (wasmtime for Windows x64, Linux x64/arm64,
                                     macOS x64/arm64) and install scripts: installs with no internet access

  python tools/build_dist.py [--skip-download]

The standalone Windows executable is built separately (tools/build_exe.py).
"""
import argparse, os, re, shutil, subprocess, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, 'dist')

# pinned so the offline zip is reproducible; keep in step with pyproject.toml
DEPS = ['yowasp-yosys==0.71.0.0.post1285', 'yowasp-runtime==1.96', 'click==8.5.1', 'platformdirs==4.14.8']
WASMTIME = 'wasmtime==47.0.1'
PLATFORMS = ['win_amd64', 'manylinux1_x86_64', 'manylinux2014_aarch64', 'macosx_10_13_x86_64', 'macosx_11_0_arm64']

INSTALL_BAT = r"""@echo off
rem Install openclb from this folder without internet access. Needs Python 3.9 or later ("py" or "python" on PATH).
setlocal
set HERE=%~dp0
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
%PY% -m pip install --no-index --find-links "%HERE%wheels" openclb
if errorlevel 1 exit /b 1
%PY% -m openclb --version
"""
INSTALL_SH = """#!/bin/sh
# Install openclb from this folder without internet access. Needs Python 3.9 or later.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="${PYTHON:-python3}"
"$PY" -m pip install --no-index --find-links "$HERE/wheels" openclb
"$PY" -m openclb --version
"""


def version():
    with open(os.path.join(ROOT, 'pyproject.toml'), encoding='utf-8') as fh:
        return re.search(r'^version\s*=\s*"([^"]+)"', fh.read(), re.M).group(1)


def run(*args):
    print('>', ' '.join(args))
    subprocess.check_call(list(args))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--skip-download', action='store_true', help='reuse dist/wheels from an earlier run')
    a = ap.parse_args()
    ver = version()
    os.makedirs(DIST, exist_ok=True)
    wheels = os.path.join(DIST, 'wheels')
    # 1. the openclb wheel
    for f in os.listdir(DIST):
        if f.startswith('openclb-') and f.endswith('.whl'):
            os.remove(os.path.join(DIST, f))
    run(sys.executable, '-m', 'pip', 'wheel', '--no-deps', '--no-build-isolation', '-w', DIST, ROOT)
    whl = [f for f in os.listdir(DIST) if f.startswith(f'openclb-{ver}-') and f.endswith('.whl')][0]
    # 2. dependency wheels
    if not a.skip_download:
        shutil.rmtree(wheels, ignore_errors=True)
        os.makedirs(wheels)
        run(sys.executable, '-m', 'pip', 'download', '--no-deps', '--only-binary=:all:', '--dest', wheels, *DEPS)
        for plat in PLATFORMS:
            run(sys.executable, '-m', 'pip', 'download', '--no-deps', '--only-binary=:all:', '--platform', plat,
                '--python-version', '3.9', '--dest', wheels, WASMTIME)
    # 3. the offline zip
    zpath = os.path.join(DIST, f'openclb-{ver}-offline.zip')
    top = f'openclb-{ver}-offline'
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(DIST, whl), f'{top}/wheels/{whl}')
        for f in sorted(os.listdir(wheels)):
            z.write(os.path.join(wheels, f), f'{top}/wheels/{f}')
        z.writestr(f'{top}/install.bat', INSTALL_BAT.replace('\n', '\r\n'))
        info = zipfile.ZipInfo(f'{top}/install.sh'); info.external_attr = 0o755 << 16
        z.writestr(info, INSTALL_SH)
        z.write(os.path.join(ROOT, 'README.md'), f'{top}/README.md')
        z.write(os.path.join(ROOT, 'LICENSE'), f'{top}/LICENSE')
    print(f'wrote {os.path.join(DIST, whl)}\nwrote {zpath} ({os.path.getsize(zpath) / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
