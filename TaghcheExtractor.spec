# -*- mode: python ; coding: utf-8 -*-
"""Portable PyInstaller spec for TaghcheExtractor.

The geckodriver path is resolved relative to the current user's Selenium
Manager cache (or a geckodriver.exe sitting next to this spec), so the build
works on any machine — no hard-coded personal paths.
"""

import glob
import os


def _find_geckodriver():
    cache = os.path.join(
        os.path.expanduser('~'), '.cache', 'selenium', 'geckodriver', 'win64')
    candidates = sorted(glob.glob(os.path.join(cache, '*', 'geckodriver.exe')),
                        reverse=True)
    if candidates:
        return candidates[0]
    local = os.path.join(SPECPATH, 'geckodriver.exe')
    return local if os.path.isfile(local) else None


_geckodriver = _find_geckodriver()
binaries = [(_geckodriver, 'geckodriver.exe')] if _geckodriver else []

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=binaries,
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='TaghcheExtractor',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
