"""Local, versioned persistence. Errors never include user paths or record contents."""
from __future__ import annotations

import json
import locale
import os
import sqlite3
import tempfile
from datetime import date, timedelta
from pathlib import Path


def defaults():
    return {
        'version': 2, 'language': 'zh-CN' if (locale.getlocale()[0] or '').lower().startswith('zh') else 'en',
        'theme': 'system', 'time_format': '24h', 'show_seconds': True, 'show_date': True,
        'font_size': 48, 'mascot': True, 'always_on_top': False, 'sound': True,
        'window': {'width': 1280, 'height': 800, 'x': None, 'y': None}, 'zones': [],
    }


def data_directory():
    return Path(os.environ.get('APPDATA') or Path.home()) / 'DesktopClock'


def normalize(raw):
    result = defaults()
    if not isinstance(raw, dict):
        return result
    for key, choices in [('language', ('zh-CN', 'en')), ('theme', ('light', 'dark', 'system')), ('time_format', ('12h', '24h'))]:
        if raw.get(key) in choices:
            result[key] = raw[key]
    for key in ('show_seconds', 'show_date', 'mascot', 'always_on_top', 'sound'):
        if type(raw.get(key)) is bool:
            result[key] = raw[key]
    if type(raw.get('font_size')) is int and 24 <= raw['font_size'] <= 80:
        result['font_size'] = raw['font_size']
    if raw.get('version') == 2 and isinstance(raw.get('window'), dict):
        for key in ('width', 'height', 'x', 'y'):
            value = raw['window'].get(key)
            if type(value) is int and -100000 <= value <= 100000:
                if key in ('width', 'height') and value < 300:
                    continue
                result['window'][key] = value
    if isinstance(raw.get('zones'), list):
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
        for zone in raw['zones']:
            if not isinstance(zone, str) or len(zone) > 100 or zone in result['zones']:
                continue
            try:
                ZoneInfo(zone)
                result['zones'].append(zone)
            except (ZoneInfoNotFoundError, ValueError):
                pass
            if len(result['zones']) == 8:
                break
    return result


class Store:
    def __init__(self, directory=None):
        self.directory = Path(directory) if directory is not None else data_directory()
        self.notices = []
        self.db = None
        self.migration_pending = None
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
        except OSError:
            self.notice('storage')
        raw = self.read('settings.json', {})
        if isinstance(raw, dict) and raw.get('version') == 1:
            self.migration_pending = raw
            backup = self.directory / 'settings.v1.backup.json'
            if backup.exists() or self.write('settings.v1.backup.json', raw):
                self.migration_pending = None
                self.notice('migrated')
            else:
                self.notice('storage')
        self.settings = normalize(raw)
        if isinstance(raw, dict) and raw.get('version') == 1 and self.migration_pending is None:
            self.write('settings.json', self.settings)
        state = self.read('state.json', {})
        self.state = state if isinstance(state, dict) else {}
        self.state.setdefault('alarms', [])
        self.state.setdefault('timers', [])
        try:
            self.db = sqlite3.connect(self.directory / 'focus.sqlite3')
            self.db.execute('CREATE TABLE IF NOT EXISTS sessions (id TEXT PRIMARY KEY, day TEXT NOT NULL, seconds INTEGER NOT NULL)')
            self.db.commit()
        except sqlite3.Error:
            self.notice('storage')
            self.db = None

    def notice(self, code):
        if code not in self.notices:
            self.notices.append(code)

    def read(self, name, fallback):
        try:
            return json.loads((self.directory / name).read_text(encoding='utf-8'))
        except FileNotFoundError:
            return fallback
        except (OSError, ValueError, TypeError):
            self.notice('corrupt')
            return fallback

    def write(self, name, value):
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.directory, prefix='.save-', delete=False) as stream:
                temporary = Path(stream.name)
                json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(self.directory / name)
            return True
        except (OSError, ValueError, TypeError):
            self.notice('storage')
            return False
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

    def save(self, state):
        if self.migration_pending is not None:
            if not self.write('settings.v1.backup.json', self.migration_pending):
                self.notice('storage')
                return False
            self.migration_pending = None
            self.notice('migrated')
        self.settings = normalize(self.settings)
        return self.write('settings.json', self.settings) & self.write('state.json', state)

    def record_focus(self, session_id, day, seconds):
        if self.db is None:
            return
        try:
            with self.db:
                self.db.execute('INSERT OR IGNORE INTO sessions VALUES (?,?,?)', (session_id, day, seconds))
        except sqlite3.Error:
            self.notice('storage')

    def statistics(self, today):
        end = date.fromisoformat(today)
        result = []
        for offset in range(6, -1, -1):
            key = (end - timedelta(days=offset)).isoformat()
            values = (0, 0)
            if self.db is not None:
                try:
                    values = self.db.execute('SELECT COUNT(*), COALESCE(SUM(seconds),0) FROM sessions WHERE day=?', (key,)).fetchone()
                except sqlite3.Error:
                    self.notice('storage')
            result.append((key, *values))
        return result

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None
