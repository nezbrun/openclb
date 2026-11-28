"""Build the Windows installer dist/openclb-<ver>-win64-setup.exe from dist/openclb-<ver>-win64.zip.

  python tools/build_installer.py      (run tools/build_exe.py first; needs Inno Setup 6)

The installer holds exactly the files of the portable zip, so both install the same tested openclb.exe. It installs
per user by default (no administrator rights; %LOCALAPPDATA%\\Programs\\openclb) or, if chosen, for all users
(Program Files), optionally adds the folder to PATH, and has an uninstaller that takes the PATH entry out again.
Script: tools/installer/openclb.iss. ISCC.exe is found on PATH, in the usual Inno Setup folders, or through ISCC.
"""
import os, re, shutil, subprocess, sys, tempfile, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, 'dist')
ISS = os.path.join(ROOT, 'tools', 'installer', 'openclb.iss')


def version():
    with open(os.path.join(ROOT, 'pyproject.toml'), encoding='utf-8') as fh:
        return re.search(r'^version\s*=\s*"([^"]+)"', fh.read(), re.M).group(1)


def find_iscc():
    cands = [os.environ.get('ISCC'), shutil.which('ISCC')]
    for base in (os.environ.get('LOCALAPPDATA'), os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles')):
        if base:
            cands.append(os.path.join(base, *(['Programs'] if base == os.environ.get('LOCALAPPDATA') else []),
                                      'Inno Setup 6', 'ISCC.exe'))
    for c in cands:
        if c and os.path.isfile(c):
            return c
    sys.exit('ISCC.exe (Inno Setup 6) not found: install it (winget install JRSoftware.InnoSetup) or set ISCC')


def main():
    ver = version()
    zpath = os.path.join(DIST, f'openclb-{ver}-win64.zip')
    if not os.path.isfile(zpath):
        sys.exit(f'{zpath} not found: run tools/build_exe.py first')
    iscc = find_iscc()
    # unpack outside OneDrive, whose sync can lock freshly written folders
    work = tempfile.mkdtemp(prefix='openclb-setup-')
    try:
        with zipfile.ZipFile(zpath) as z:
            z.extractall(work)
        src = os.path.join(work, f'openclb-{ver}-win64')
        subprocess.check_call([iscc, '/Q', f'/DAppVersion={ver}', f'/DSourceDir={src}', f'/DOutputDir={DIST}', ISS])
    finally:
        shutil.rmtree(work, ignore_errors=True)
    out = os.path.join(DIST, f'openclb-{ver}-win64-setup.exe')
    print(f'wrote {out} ({os.path.getsize(out) / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
