"""Build the standalone Windows executable dist/openclb-<ver>-win64.zip (openclb.exe + its folder; no Python needed).

  python tools/build_exe.py          (needs: pip install pyinstaller, and openclb installed in this Python)

One-folder mode, not --onefile: the Yosys WebAssembly module (~17 MB) would otherwise be unpacked on every run.
"""
import os, re, shutil, subprocess, sys, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, 'dist')
# OPENCLB_EXE_WORK: PyInstaller's work folder elsewhere, e.g. outside OneDrive, whose sync locks it ("Access is denied")
WORK = os.environ.get('OPENCLB_EXE_WORK') or os.path.join(ROOT, 'build', 'pyinstaller')


def version():
    with open(os.path.join(ROOT, 'pyproject.toml'), encoding='utf-8') as fh:
        return re.search(r'^version\s*=\s*"([^"]+)"', fh.read(), re.M).group(1)


def main():
    ver = version()
    entry = os.path.join(WORK, 'openclb_main.py')
    os.makedirs(WORK, exist_ok=True)
    with open(entry, 'w', encoding='utf-8') as fh:
        fh.write('import sys\nfrom openclb.cli import main\nsys.exit(main())\n')
    out = os.path.join(WORK, 'dist')
    shutil.rmtree(out, ignore_errors=True)
    subprocess.check_call([
        sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--console', '--name', 'openclb',
        '--distpath', out, '--workpath', os.path.join(WORK, 'build'), '--specpath', WORK,
        # package data (drivers, Yosys wasm, wasmtime's native library) is not found by import analysis
        '--collect-all', 'openclb', '--collect-all', 'yowasp_yosys', '--collect-all', 'yowasp_runtime',
        '--collect-all', 'wasmtime', '--copy-metadata', 'yowasp-yosys', '--copy-metadata', 'openclb',
        entry])
    os.makedirs(DIST, exist_ok=True)
    zpath = os.path.join(DIST, f'openclb-{ver}-win64.zip')
    src = os.path.join(out, 'openclb')
    with zipfile.ZipFile(zpath, 'w', zipfile.ZIP_DEFLATED) as z:
        for d, _, files in os.walk(src):
            for f in files:
                p = os.path.join(d, f)
                z.write(p, os.path.join(f'openclb-{ver}-win64', os.path.relpath(p, src)))
        z.write(os.path.join(ROOT, 'README.md'), f'openclb-{ver}-win64/README.md')
        z.write(os.path.join(ROOT, 'LICENSE'), f'openclb-{ver}-win64/LICENSE')
    print(f'wrote {zpath} ({os.path.getsize(zpath) / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
