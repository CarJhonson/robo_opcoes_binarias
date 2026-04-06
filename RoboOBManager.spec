# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['app_entry.py'],
    pathex=[],
    binaries=[],
    datas=[('config.toml', '.')],
    hiddenimports=['websocket', 'pysher', 'mss', 'numpy', 'cv2', 'pytesseract', 'requests'],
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
    name='RoboOBManager',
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
    icon=['assets\\robo_opcoes_binarias.ico'],
)
