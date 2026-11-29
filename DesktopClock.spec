# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files

a = Analysis(
    ['desktop_clock/__main__.py'], pathex=['.'], binaries=[],
    datas=[('desktop_clock/assets/mascot.png', 'desktop_clock/assets'),
           ('desktop_clock/assets/reminder.wav', 'desktop_clock/assets')] + collect_data_files('tzdata'),
    hiddenimports=['zoneinfo', 'tzdata'], hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['tkinter', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets',
              'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtPdf', 'requests', 'pip_audit', 'PIL'],
    noarchive=False, optimize=1,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True,
    name='DesktopClock', debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, console=False, disable_windowed_traceback=True,
    icon='build/icon.ico', version='build/windows_version_info.txt',
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='DesktopClock')
