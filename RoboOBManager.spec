# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = [('config.toml', '.')]
datas += collect_data_files('certifi')

hiddenimports = [
    'websocket',
    'pysher',
    'mss',
    'numpy',
    'cv2',
    'pytesseract',
    'requests',
    'certifi',
    'PySide6.QtCore',
    'PySide6.QtGui',
    'PySide6.QtWidgets',
    'iqoptionapi',
    'iqoptionapi.stable_api',
    'iqoptionapi.api',
    'iqoptionapi.constants',
    'iqoptionapi.ws',
    'iqoptionapi.http',
    'robo_opcoes_binarias.iqoptionapi_compat',
    'robo_opcoes_binarias.iq_api_broker',
    'robo_opcoes_binarias.iq_chart_analyzer',
    'robo_opcoes_binarias.bollinger_engine',
]
try:
    hiddenimports += collect_submodules('iqoptionapi')
except Exception:
    pass


a = Analysis(
    ['app_entry.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineQuick', 'PySide6.QtWebView'],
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
