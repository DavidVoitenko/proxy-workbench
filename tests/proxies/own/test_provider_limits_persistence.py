"""Private queue limits in a synthetic encrypted store, without OS credentials or network."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_provider_limits import Checks, PASSED, TARGET


PASSWORD = 'synthetic file password only'
LABEL = 'Private alpha provider'
TEMP = 'Temporary provider'


class LimitPersistence(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / file_vault.FILENAME
        self.open_desk()
        self.counter = 0

    def open_desk(self):
        self.desk = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(self.desk.close)

    def restart(self):
        self.desk.close()
        self.open_desk()
        self.desk.handle('vault-unlock', dict(password=PASSWORD))

    def add(self, provider=LABEL, count=1, storage='file'):
        if storage == 'file' and not self.path.exists():
            self.desk.handle('vault-create', dict(password=PASSWORD, confirm=True))
        number = self.counter
        self.counter += count
        hosts = [f'private-{n}.invalid:8123' for n in range(number, self.counter)]
        ticket = self.desk.handle('preview', dict(text='\n'.join(hosts)))['ticket']
        result = self.desk.handle('import', dict(ticket=ticket, storage=storage, provider=provider))
        return [row['id'] for row in result['items'] if row['proxy'].split('://')[1] in hosts]

    def limits(self, **body):
        return self.desk.handle('provider-limits', body)

    def check(self, ids):
        return self.desk.handle('check', dict(ids=ids, target=TARGET))

    def test_explicit_file_choice_survives_restart_before_first_status_read(self):
        ids = self.add(count=6)
        self.assertEqual(self.limits(storage='file', limits={LABEL.upper(): 2})['file_limits'], {LABEL: 2})
        self.assertEqual(list(self.home.iterdir()), [self.path])
        raw = self.path.read_bytes()
        self.assertTrue(raw.startswith(file_vault.MAGIC))
        for marker in (LABEL, LABEL.casefold(), *ids, 'private-0.invalid', PASSWORD, 'private_provider_limits'):
            self.assertNotIn(marker.encode(), raw)
        self.restart()
        checks = Checks(dict.fromkeys(ids, LABEL), 2)
        with patch.object(personal_check, 'check_one', checks):
            self.assertTrue(self.check(ids)['started'])
            self.assertTrue(checks.ready.wait(3))
            state = self.limits()
            self.assertEqual((state['active'], state['queued']), ({LABEL: 2}, {LABEL: 4}))
            self.assertEqual(state['file_providers'], [LABEL])
            self.assertEqual(state['limited'], [LABEL])
            with self.assertRaisesRegex(personal.PersonalError, 'busy'):
                self.limits(storage='file', limits={})
            checks.release.set()
            self.desk.worker.join(3)
        self.assertFalse(self.desk.running)
        self.assertEqual(checks.peaks[LABEL], 2)
        self.assertEqual(self.desk.progress['checked'], len(ids))

    def test_session_never_creates_a_file_or_changes_old_vault_contents(self):
        self.add(TEMP, storage='session')
        self.limits(limits={TEMP: 1})
        self.assertFalse(list(self.home.iterdir()))
        self.add()
        old = self.path.read_bytes()
        self.assertEqual(self.limits()['file_limits'], {})
        self.limits(storage='session', limits={TEMP: 2, LABEL: 1})
        self.assertEqual(self.limits()['session_limits'], {TEMP: 2, LABEL: 1})
        with self.assertRaisesRegex(personal.PersonalError, 'unknown_provider'):
            self.limits(storage='file', limits={LABEL: 3, TEMP: 1})
        self.restart()
        self.assertEqual(self.limits()['limits'], {})
        self.assertEqual(self.path.read_bytes(), old)
        self.assertIsNone(self.desk._db['file'].execute(
            "SELECT 1 FROM sqlite_master WHERE name='private_provider_limits'").fetchone())

    def test_file_and_session_share_the_stricter_limit_and_reset_independently(self):
        self.add()
        self.add(LABEL, storage='session')
        self.limits(storage='file', limits={LABEL: 2})
        sealed = self.path.read_bytes()
        self.assertEqual(self.limits(limits={LABEL: 7})['limits'], {LABEL: 2})
        self.assertEqual(self.limits(storage='session', limits={LABEL: 1})['limits'], {LABEL: 1})
        self.assertEqual(self.limits(limits={})['limits'], {LABEL: 2})
        self.assertEqual(self.path.read_bytes(), sealed)
        self.limits(limits={LABEL: 3})
        self.desk.handle('vault-lock', {})
        self.assertEqual(self.limits()['limits'], {LABEL: 3})
        self.assertNotIn('file_limits', self.limits())
        self.desk.handle('vault-unlock', dict(password=PASSWORD))
        self.assertEqual(self.limits()['limits'], {LABEL: 2})
        self.assertEqual(self.limits(storage='file', limits={})['limits'], {LABEL: 3})
        self.restart()
        self.assertEqual(self.limits()['limits'], {})

    def test_replacement_is_atomic_and_uses_only_available_file_providers(self):
        self.add()
        self.add('Other')
        self.limits(storage='file', limits={LABEL: 1, 'Other': 4})
        for limits in ({LABEL: True}, {LABEL: 9}, {LABEL: 2, LABEL.upper(): 1}, {LABEL: 7, TEMP: 2}):
            with self.assertRaises(personal.PersonalError):
                self.limits(storage='file', limits=limits)
        self.restart()
        self.assertEqual(self.limits()['limits'], {LABEL: 1, 'Other': 4})
        self.limits(storage='file', limits={'Other': 3})
        self.restart()
        self.assertEqual(self.limits()['limits'], {'Other': 3})

    def test_locked_file_and_unsupported_destination_never_fall_back(self):
        with self.assertRaisesRegex(personal.PersonalError, 'vault_locked'):
            self.limits(storage='file', limits={})
        for destination in ('system', 'other', None, False):
            with self.assertRaisesRegex(personal.PersonalError, 'select_storage'):
                self.limits(storage=destination, limits={})
        self.assertFalse(list(self.home.iterdir()))
        self.add()
        self.limits(storage='file', limits={LABEL: 1})
        self.desk.handle('vault-lock', {})
        self.assertNotIn(LABEL, str(self.limits()))
        with self.assertRaisesRegex(personal.PersonalError, 'vault_locked'):
            self.limits(storage='file', limits={})
        self.desk.handle('vault-unlock', dict(password=PASSWORD))
        self.assertEqual(self.limits()['limits'], {LABEL: 1})

    def test_write_failure_relocks_and_reopening_recovers_last_confirmed_settings(self):
        self.add()
        self.add(TEMP, storage='session')
        self.limits(limits={TEMP: 5})
        self.limits(storage='file', limits={LABEL: 1})
        previous = self.path.read_bytes()
        with patch.object(self.desk._file, 'save', side_effect=OSError('private-marker')):
            with self.assertRaisesRegex(personal.PersonalError, '^vault_write$'):
                self.limits(storage='file', limits={LABEL: 8})
        self.assertEqual(self.path.read_bytes(), previous)
        self.assertEqual(self.limits()['limits'], {TEMP: 5})
        self.assertIsNone(self.desk._file)
        self.desk.handle('vault-unlock', dict(password=PASSWORD))
        self.assertEqual(self.limits()['limits'], {TEMP: 5, LABEL: 1})

    def test_external_replacement_cannot_be_overwritten_by_a_stale_editor(self):
        self.add()
        self.limits(storage='file', limits={LABEL: 2})
        other = personal.PersonalDesk(self.home, system_vault_factory=lambda: None)
        self.addCleanup(other.close)
        other.handle('vault-unlock', dict(password=PASSWORD))
        other.handle('provider-limits', dict(storage='file', limits={LABEL: 3}))
        other.close()
        changed = self.path.read_bytes()
        with self.assertRaisesRegex(personal.PersonalError, 'vault_changed'):
            self.limits(storage='file', limits={})
        self.assertEqual(self.path.read_bytes(), changed)
        self.assertNotIn('file_unlocked', self.limits())
        self.desk.handle('vault-unlock', dict(password=PASSWORD))
        self.assertEqual(self.limits()['limits'], {LABEL: 3})

    def test_incompatible_settings_table_refuses_reset_instead_of_claiming_success(self):
        self.add()
        conn = self.desk._db['file']
        conn.execute('CREATE TABLE private_provider_limits(unknown TEXT)')
        conn.execute("INSERT INTO private_provider_limits VALUES('fixture')")
        self.assertTrue(self.limits()['file_limits_invalid'])
        with self.assertRaisesRegex(personal.PersonalError, 'vault_write'):
            self.limits(storage='file', limits={})
        self.assertEqual(conn.execute('SELECT count(*) FROM private_provider_limits').fetchone()[0], 1)

    def test_damaged_setting_blocks_affected_checks_until_explicit_file_reset(self):
        ids = self.add()
        self.limits(storage='file', limits={LABEL: 2})
        self.desk._db['file'].execute('UPDATE private_provider_limits SET ceiling=0')
        self.restart()
        same = self.add(LABEL, storage='session')
        other = self.add(TEMP, storage='session')
        self.assertTrue(self.limits()['file_limits_invalid'])
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_limits'):
            self.limits(storage='file', limits={LABEL: 7})
        with patch.object(personal_check, 'check_one', return_value=PASSED) as check:
            for selected in (ids, same):
                with self.assertRaisesRegex(personal.PersonalError, 'invalid_limits'):
                    self.check(selected)
            check.assert_not_called()
            self.check(other)
            self.desk.worker.join(3)
            self.assertEqual(check.await_count, 1)
        self.assertFalse(self.limits(storage='file', limits={})['file_limits_invalid'])
        self.restart()
        self.assertFalse(self.limits()['file_limits_invalid'])
        self.assertEqual(self.limits()['limits'], {})
