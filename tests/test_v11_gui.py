import os
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(os.environ.get('CLOCK_GUI_TESTS') == '1', 'Qt GUI integration opt-in')
class GuiTests(unittest.TestCase):
    def test_user_labels_are_plain_text_not_rich_resources(self):
        from desktop_clock.window import MainWindow
        from desktop_clock.store import Store
        from PySide6.QtCore import Qt
        with tempfile.TemporaryDirectory(dir='.') as directory:
            window = MainWindow(Store(Path(directory)), testing=True)
            try:
                label = window.label('<b>literal reminder</b>')
                self.assertEqual(label.textFormat(), Qt.TextFormat.PlainText)
                self.assertEqual(label.text(), '<b>literal reminder</b>')
            finally:
                window.exit_app()
                window.deleteLater()
    @classmethod
    def setUpClass(cls):
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_pages_language_theme_settings_and_restart(self):
        from desktop_clock.window import MainWindow, asset
        from desktop_clock.store import Store
        from desktop_clock.engine import Timer
        with tempfile.TemporaryDirectory(dir='.') as directory:
            window = MainWindow(Store(Path(directory)), testing=True)
            window.show()
            self.app.processEvents()
            try:
                self.assertTrue(window.isVisible())
                self.assertEqual(window.stack.count(), 6)
                self.assertTrue(asset('mascot.png').exists())
                for index in range(6):
                    window.navigate(index)
                    self.app.processEvents()
                    self.assertEqual(window.stack.currentIndex(), index)
                window.change('theme', 'dark')
                window.change('language', 'en', rebuild=True)
                window.engine.timers.append(Timer('test', 'temporary', 60))
                window.update_rows()
                window.engine.start_timer('test')
                window.save()
                window.tick()
                self.assertEqual(window.timer_table.rowCount(), 1)
                self.assertIn('Desktop Clock', window.windowTitle())
                window.exit_app()
                self.app.processEvents()
                restored = MainWindow(Store(Path(directory)), testing=True)
                self.assertEqual(restored.store.settings['theme'], 'dark')
                self.assertEqual(restored.store.settings['language'], 'en')
                self.assertFalse(restored.engine.timers[0].running)
                restored.exit_app()
            finally:
                window.store.close()
                window.deleteLater()
                self.app.processEvents()

    def test_recover_window_outside_displays(self):
        from desktop_clock.window import MainWindow
        from desktop_clock.store import Store
        with tempfile.TemporaryDirectory(dir='.') as directory:
            window = MainWindow(Store(Path(directory)), testing=True)
            window.move(-50000, -50000)
            window.keep_visible()
            self.assertTrue(self.app.primaryScreen().availableGeometry().intersects(window.frameGeometry()))
            window.exit_app()
            window.deleteLater()
            self.app.processEvents()

    def test_overview_shows_one_time_alarm_beyond_next_week(self):
        from desktop_clock.window import MainWindow, local_now
        from desktop_clock.store import Store
        from desktop_clock.engine import Alarm
        from datetime import timedelta
        with tempfile.TemporaryDirectory(dir='.') as directory:
            window = MainWindow(Store(Path(directory)), testing=True)
            now = local_now()
            day = (now + timedelta(days=30)).date().isoformat()
            window.engine.alarms.append(Alarm('future', 'future-test', '12:00', date=day))
            self.assertIn('future-test', window.next_alarm_label(now))
            window.exit_app()
            window.deleteLater()

    def test_edit_keeps_disabled_alarm_and_fired_date(self):
        from desktop_clock.window import MainWindow, AlarmDialog
        from desktop_clock.engine import Alarm
        from desktop_clock.store import Store
        from unittest.mock import patch
        with tempfile.TemporaryDirectory(dir='.') as directory:
            window = MainWindow(Store(Path(directory)), testing=True)
            try:
                alarm = Alarm('kept', 'original', '12:00', weekdays=[0], enabled=False, last_fired='2026-11-29')
                window.engine.alarms.append(alarm)
                window.update_rows()
                window.alarm_table.selectRow(0)
                replacement = Alarm('kept', 'renamed', '12:00', weekdays=[0])
                with patch.object(AlarmDialog, 'exec', return_value=1), patch.object(AlarmDialog, 'value', return_value=replacement):
                    window.edit_alarm()
                self.assertFalse(window.engine.alarms[0].enabled)
                self.assertEqual(window.engine.alarms[0].last_fired, '2026-11-29')
            finally:
                window.exit_app()
                window.deleteLater()
