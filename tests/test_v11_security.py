import tempfile
import unittest
from pathlib import Path
from tools.security_check import findings, check_png, package_check
from desktop_clock.engine import Engine
from desktop_clock.store import Store


class SecurityTests(unittest.TestCase):
    def test_sanitized_image_has_only_pixel_chunks(self):
        check_png(Path('desktop_clock/assets/mascot.png'))

    def test_redacted_detector_finds_synthetic_token(self):
        token = ('gh' + 'p_' + 'A' * 30).encode()
        self.assertEqual(findings(token), ['token'])

    def test_package_rejects_real_user_data(self):
        with tempfile.TemporaryDirectory(dir='.') as directory:
            root = Path(directory)
            (root / 'settings.json').write_text('{}')
            self.assertTrue(any(path == 'settings.json' for path, _rules in package_check(root)))

    def test_package_rejects_renamed_assets_and_settings_backup(self):
        with tempfile.TemporaryDirectory(dir='.') as directory:
            root = Path(directory)
            assets = root / '_internal/desktop_clock/assets'
            assets.mkdir(parents=True)
            (assets / 'private-copy.png').write_bytes(b'not-for-release')
            (root / 'settings.v1.backup.json').write_text('{}')
            issues = package_check(root)
            self.assertTrue(any('private-copy.png' in p for p, _ in issues))
            self.assertTrue(any('settings.v1.backup.json' in p for p, _ in issues))

    def test_bad_restore_records_are_skipped(self):
        engine = Engine()
        engine.restore({'timers': [{'id': 'bad', 'name': 'test', 'duration': -1}], 'alarms': [None], 'focus': {'phase': 'unknown'}})
        self.assertEqual(engine.timers, [])
        self.assertEqual(engine.alarms, [])
        self.assertTrue(engine.recovered_invalid)

    def test_storage_denial_keeps_memory_settings_usable(self):
        with tempfile.TemporaryDirectory(dir='.') as directory:
            file = Path(directory) / 'not-directory'
            file.write_text('occupied')
            store = Store(file)
            self.assertEqual(store.settings['version'], 2)
            self.assertFalse(store.save({'timers': []}))
            self.assertIn('storage', store.notices)
            store.close()
