import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from desktop_clock.store import Store
from desktop_clock.engine import Engine, Alarm, Timer


class StoreTests(unittest.TestCase):
    def test_failed_migration_backup_never_overwrites_old_settings(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir='.') as folder:
            root = Path(folder)
            raw = json.dumps({'version': 1, 'language': 'en'})
            (root / 'settings.json').write_text(raw)
            original = Store.write
            with patch.object(Store, 'write', lambda store, name, value: False if name == 'settings.v1.backup.json' else original(store, name, value)):
                store = Store(root)
                try:
                    store.save({'timers': []})
                    self.assertEqual((root / 'settings.json').read_text(), raw)
                    self.assertNotIn('migrated', store.notices)
                finally:
                    store.close()
    def test_migrate_v1_and_backup(self):
        with tempfile.TemporaryDirectory(dir='.') as folder:
            path = Path(folder)
            (path / 'settings.json').write_text(json.dumps({'version': 1, 'language': 'en', 'theme': 'light', 'time_format': '12h', 'window': {'x': -100, 'y': 80}}))
            store = Store(path)
            self.assertEqual(store.settings['version'], 2)
            self.assertEqual(store.settings['language'], 'en')
            self.assertEqual(store.settings['window']['width'], 1280)
            self.assertTrue((path / 'settings.v1.backup.json').exists())
            store.close()

    def test_invalid_settings_and_state_still_usable(self):
        with tempfile.TemporaryDirectory(dir='.') as folder:
            path = Path(folder)
            (path / 'settings.json').write_text('{broken')
            (path / 'state.json').write_text('{broken')
            store = Store(path)
            self.assertEqual(store.settings['version'], 2)
            self.assertEqual(store.state['timers'], [])
            self.assertTrue(store.notices)
            store.close()

    def test_focus_history_idempotent(self):
        with tempfile.TemporaryDirectory(dir='.') as folder:
            store = Store(Path(folder))
            store.record_focus('session1', '2026-11-29', 1500)
            store.record_focus('session1', '2026-11-29', 1500)
            self.assertEqual(store.statistics('2026-11-29')[-1], ('2026-11-29', 1, 1500))
            store.close()


class EngineTests(unittest.TestCase):
    def test_timer_snapshot_clamps_floating_point_roundoff(self):
        e = self.make_engine()
        self.elapsed = 100.002
        e.timers.append(Timer('roundoff', 'test', 60))
        e.start_timer('roundoff')
        state = e.snapshot()
        self.assertLessEqual(state['timers'][0]['remaining'], 60)
        restored = self.make_engine()
        restored.restore(state)
        self.assertEqual(len(restored.timers), 1)
    def test_one_time_alarm_missed_during_long_suspend_is_summarized(self):
        from datetime import timedelta
        engine = self.make_engine()
        engine.alarms.append(Alarm('old', 'old', '08:01', date='2026-11-29'))
        self.wall += timedelta(days=12)
        self.assertEqual([e['kind'] for e in engine.poll()], ['missed'])
        self.assertFalse(engine.alarms[0].enabled)
    def make_engine(self, zone='Asia/Shanghai'):
        self.wall = datetime(2026, 11, 29, 8, 0, tzinfo=ZoneInfo(zone))
        self.elapsed = 100.0
        self.active = 100.0
        return Engine(lambda: self.wall, lambda: self.elapsed, lambda: self.active)

    def test_alarm_once_snooze_and_dedup(self):
        e = self.make_engine()
        e.alarms.append(Alarm('a', 'test', '08:01', date='2026-11-29'))
        self.wall = self.wall.replace(minute=1)
        events = e.poll()
        self.assertEqual([x['kind'] for x in events], ['alarm'])
        self.assertEqual(e.poll(), [])
        e.snooze('a')
        self.elapsed += 300
        self.active += 300
        self.assertEqual(e.poll()[0]['kind'], 'alarm')

    def test_alarm_sleep_catchup_and_old_summary(self):
        e = self.make_engine()
        e.alarms = [Alarm('a', 'recent', '08:09', date='2026-11-29'), Alarm('b', 'old', '08:01', date='2026-11-29')]
        self.wall = self.wall.replace(minute=15)
        self.assertEqual(sorted(x['kind'] for x in e.poll()), ['alarm', 'missed'])
        self.assertEqual(e.poll(), [])

    def test_timer_counts_sleep_and_ignores_wall_changes(self):
        e = self.make_engine()
        e.timers.append(Timer('t', 'tea', 60))
        e.start_timer('t')
        self.elapsed += 61
        self.wall = self.wall.replace(hour=3)
        self.assertEqual(e.poll()[0]['kind'], 'timer')
        self.assertEqual(e.poll(), [])

    def test_restart_restores_timer_paused(self):
        e = self.make_engine()
        e.timers.append(Timer('t', 'tea', 60))
        e.start_timer('t')
        self.elapsed += 20
        state = e.snapshot()
        restored = self.make_engine()
        restored.restore(state)
        self.assertFalse(restored.timers[0].running)
        self.assertEqual(restored.timers[0].remaining, 40)

    def test_focus_completed_once_and_sleep_interrupted(self):
        e = self.make_engine()
        e.focus.work_minutes = 1
        e.reset_focus()
        e.start_focus()
        self.elapsed += 61
        self.active += 61
        events = e.poll()
        self.assertEqual(events[0]['kind'], 'focus_complete')
        self.assertEqual(e.focus.completed, 1)
        self.assertEqual(e.poll(), [])
        e.start_focus()
        self.elapsed += 301
        self.active += 1
        self.assertEqual(e.poll()[0]['kind'], 'focus_interrupted')
        self.assertEqual(e.focus.completed, 1)

    def test_dst_nonexistent_time_skipped_and_fold_once(self):
        e = self.make_engine('America/New_York')
        self.wall = datetime(2026, 3, 8, 1, 59, tzinfo=ZoneInfo('America/New_York'))
        e.last_wall = self.wall
        e.alarms = [Alarm('a', 'gap', '02:30', weekdays=[6])]
        self.wall = datetime(2026, 3, 8, 3, 1, tzinfo=self.wall.tzinfo)
        self.assertEqual(e.poll(), [])
        self.wall = datetime(2026, 11, 1, 0, 59, tzinfo=self.wall.tzinfo)
        e.last_wall = self.wall
        e.alarms = [Alarm('b', 'fold', '01:30', weekdays=[6])]
        self.wall = self.wall.replace(hour=1, minute=30)
        self.assertEqual(len(e.poll()), 1)
        self.wall = self.wall.replace(fold=1)
        self.assertEqual(e.poll(), [])


if __name__ == '__main__':
    unittest.main()
