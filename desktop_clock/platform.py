"""Small Windows integrations; never send network traffic."""
import os
import sys
from pathlib import Path


def startup_path():
    return Path(os.environ.get('APPDATA', Path.home())) / 'Microsoft/Windows/Start Menu/Programs/Startup/DesktopClock.cmd'


def startup_command(executable):
    if any(c in executable for c in '\r\n%'):
        raise ValueError('Unsupported executable path')
    # Explicit UTF-8 code page allows paths with Chinese/non-ASCII characters.
    return '@echo off\r\nchcp 65001 >nul\r\nstart "" "' + executable + '" --tray\r\n'


def set_autostart(enabled):
    path = startup_path()
    if not enabled:
        path.unlink(missing_ok=True)
        return
    if not getattr(sys, 'frozen', False):
        raise ValueError('Autostart requires the packaged application')
    executable = str(Path(sys.executable).resolve())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(startup_command(executable).encode('utf-8'))


def autostart_enabled():
    path = startup_path()
    try:
        return path.is_file() and str(Path(sys.executable).resolve()) in path.read_text(encoding='utf-8')
    except OSError:
        return False
