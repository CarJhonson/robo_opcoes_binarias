# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files

datas = [('config.toml', '.')]
datas += collect_data_files('certifi')


a = Analysis(
    ['mend_publisher_ui_entry.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=['robo_opcoes_binarias.mend_publisher', 'robo_opcoes_binarias.mend_publisher_ui', 'robo_opcoes_binarias.ui', 'robo_opcoes_binarias.config', 'robo_opcoes_binarias.logging_conf', 'certifi', 'PySide6.QtCore', 'PySide6.QtGui', 'PySide6.QtWidgets'],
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
    name='MendSignalPublisherUI',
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
