"""Offline tests for transient Windows PermissionError handling in desktop modules."""
from __future__ import annotations

from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base import held, local_files
from proxy_workbench.base.storage import db
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.desktop import artifacts, control, profile, windows_events
from proxy_workbench.desktop.updates import desktop as updates, self_install, self_update, version_notice


def _flaky(target, real, *, fail_times, exc=PermissionError('held'), when=lambda *a, **k: True):
    """Raise `exc` up to `fail_times` times when `when` matches, then delegate to `real`."""
    state = {'calls': 0, 'failed': 0}

    def wrapper(*args, **kwargs):
        if when(*args, **kwargs):
            state['calls'] += 1
            if state['failed'] < fail_times:
                state['failed'] += 1
                raise exc
        return real(*args, **kwargs)

    return wrapper, state


class HeldBase(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.enterContext(patch.object(held, 'TRIES', 3))
        self.enterContext(patch.object(held, 'PAUSE', 0))
        self.layout = profile.Layout(self.root / 'data', self.root / 'cache', self.root / 'logs',
                                     'per-user', self.root / 'data', 'test')
        self.layout.data.mkdir(parents=True, exist_ok=True)


class SelfUpdateHeldTests(HeldBase):
    def _state(self, **extra):
        state = dict(auto=False, checked_at=100, version='', notes='', code='', ready=None, failed=None, installed=None)
        state.update(extra)
        return state

    def test_load_retries_stat_permission_error(self):
        path = self.layout.data / self_update.STATE
        saved = self._state(checked_at=1234)
        path.write_text(json.dumps(saved), encoding='utf-8')
        real_stat = Path.stat
        flaky, calls = _flaky(path, real_stat, fail_times=1, when=lambda p, **k: p == path)
        with patch.object(Path, 'stat', flaky):
            self.assertEqual(self_update._load(path), dict(saved, keep_connection=False))
        self.assertEqual(calls['failed'], 1)

    def test_load_persistent_permission_error_uses_fallback(self):
        path = self.layout.data / self_update.STATE
        saved = self._state(checked_at=1234)
        path.write_text(json.dumps(saved), encoding='utf-8')
        always, calls = _flaky(path, Path.read_text, fail_times=99, when=lambda p, *a, **k: p == path)
        with patch.object(Path, 'read_text', always):
            self.assertEqual(self_update._load(path, fallback=saved), saved)
            self.assertEqual(self_update._load(path), self_update._EMPTY)
        self.assertEqual(calls['calls'], 6)

    def test_came_up_does_not_confirm_on_persistent_permission_error(self):
        path = self.layout.data / self_update.STATE
        installed = dict(version='9.1.0', before='9.0.0', backup='b.bak', token='tok', confirmed=False, starts=0)
        path.write_text(json.dumps(self._state(installed=installed)), encoding='utf-8')
        updater = self_update.SelfUpdate(self.layout.data, self.layout.cache, current='9.0.0',
                                         place=self_install.Installation('appimage', self.root / 'app', 'linux.AppImage'))
        self.addCleanup(updater.close)
        child = SimpleNamespace(poll=lambda: 1)
        always, calls = _flaky(path, Path.read_text, fail_times=99, when=lambda p, *a, **k: p == path)
        with patch.object(self_update, 'word', return_value=None), patch.object(Path, 'read_text', always):
            self.assertFalse(updater._came_up(child))
        self.assertEqual(calls['calls'], 3)

    def test_give_back_preserves_state_on_persistent_permission_error(self):
        path = self.layout.data / self_update.STATE
        installed = dict(version='9.1.0', before='9.0.0', backup='b.bak', token='tok', confirmed=False, starts=0)
        path.write_text(json.dumps(self._state(auto=False, installed=installed)), encoding='utf-8')
        updater = self_update.SelfUpdate(self.layout.data, self.layout.cache, current='9.0.0',
                                         place=self_install.Installation('appimage', self.root / 'app', 'linux.AppImage'))
        self.addCleanup(updater.close)
        exchange = Mock(version='9.1.0')
        exchange.restore.return_value = True
        always, _ = _flaky(path, Path.read_text, fail_times=99, when=lambda p, *a, **k: p == path)
        with patch.object(self_update, '_nothing_left_to_import'), \
                patch.object(self_install, 'list_version') as list_version, \
                patch.object(self_install, 'give_data_back') as give_data_back, \
                patch.object(Path, 'read_text', always):
            self.assertTrue(updater._give_back(exchange))
        list_version.assert_called_once_with(updater.place, '9.0.0')
        give_data_back.assert_called_once_with(updater.data, 'b.bak')
        written = json.loads(path.read_text(encoding='utf-8'))
        self.assertIs(written['auto'], False)
        self.assertIsNone(written['installed'])


class GiveDataBackHeldTests(HeldBase):
    def _make_dbs(self):
        live = self.layout.data / db.DB_FILENAME
        db.migrate(live)
        manifest = db.create_backup(live, self.layout.data / db.BACKUP_DIRNAME, reason='before',
                                    app_version='9.0.0', verify=True)
        with closing(sqlite3.connect(live)) as conn:
            conn.execute(f'PRAGMA user_version = {db.SCHEMA_VERSION + 1}')
            conn.commit()
        return live, str(manifest.path)

    def test_give_data_back_retries_transient_replace(self):
        live, backup = self._make_dbs()
        flaky, calls = _flaky(live, os.replace, fail_times=1, when=lambda s, d: Path(s) == live)
        with patch.object(os, 'replace', flaky):
            self_install.give_data_back(self.layout.data, backup)
        self.assertEqual(calls['calls'], 2)
        with closing(sqlite3.connect(live)) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], db.SCHEMA_VERSION)
        self.assertTrue(live.with_name(live.name + '.newer').is_file())


class LocalFilesHeldTests(HeldBase):
    def _fake_nt(self, rename=None, unlink=None):
        return SimpleNamespace(
            name='nt',
            O_RDONLY=os.O_RDONLY, O_WRONLY=os.O_WRONLY, O_CREAT=os.O_CREAT, O_EXCL=os.O_EXCL,
            O_BINARY=getattr(os, 'O_BINARY', 0), O_NOFOLLOW=getattr(os, 'O_NOFOLLOW', 0),
            rename=rename or os.rename,
            unlink=unlink or os.unlink,
            fdopen=os.fdopen, open=os.open, fstat=os.fstat, fsync=os.fsync,
            stat=os.stat, path=os.path, urandom=os.urandom,
        )

    def test_publish_windows_retries_permission_error_only(self):
        flaky, calls = _flaky('src', lambda s, d: None, fail_times=1)
        with patch.object(local_files, 'os', self._fake_nt(rename=flaky)):
            local_files._publish(None, 'src', 'dst')
        self.assertEqual(calls['calls'], 2)

        always, calls = _flaky('src', lambda s, d: None, fail_times=99)
        with patch.object(local_files, 'os', self._fake_nt(rename=always)):
            with self.assertRaises(PermissionError):
                local_files._publish(None, 'src', 'dst')
        self.assertEqual(calls['calls'], 3)

        exists, calls = _flaky('src', lambda s, d: None, fail_times=99, exc=FileExistsError('exists'))
        with patch.object(local_files, 'os', self._fake_nt(rename=exists)):
            with self.assertRaises(FileExistsError):
                local_files._publish(None, 'src', 'dst')
        self.assertEqual(calls['calls'], 1)

    def test_publish_private_file_cleanup_retries_unlink(self):
        target = self.root / 'out.txt'
        flaky_unlink, calls = _flaky(target, os.unlink, fail_times=1)
        with patch.object(local_files, '_publish', side_effect=OSError('stop')), \
                patch.object(local_files.os, 'unlink', flaky_unlink):
            with self.assertRaises(OSError):
                local_files.publish_private_file(target, b'secret')
        self.assertEqual(calls['calls'], 2)
        self.assertFalse(list(self.root.glob('.pwb-write-*')))


class WindowsEventsHeldTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(windows_events, '_SAMPLE_PAUSE_S', 0))

    def _observer(self, read):
        observer = windows_events.WindowsEvents(Mock())
        observer._read = read
        return observer

    def test_sample_retries_transient_error_and_nonzero_status(self):
        calls = []

        def nonzero(pointer):
            calls.append(1)
            if len(calls) == 1:
                return 5
            pointer._obj.ConnectivityLevel = 3
            return 0

        self.assertEqual(self._observer(nonzero)._sample(), 'internet_access')
        self.assertEqual(len(calls), 2)

        calls.clear()

        def raising(pointer):
            calls.append(1)
            if len(calls) == 1:
                raise OSError('transient')
            pointer._obj.ConnectivityLevel = 3
            return 0

        self.assertEqual(self._observer(raising)._sample(), 'internet_access')
        self.assertEqual(len(calls), 2)

    def test_sample_persistent_failure_returns_unsettled_after_three_tries(self):
        calls = []

        def fail(pointer):
            calls.append(1)
            return 5

        self.assertEqual(self._observer(fail)._sample(), 'network_unsettled')
        self.assertEqual(len(calls), 3)

    def test_sample_returns_valid_withdrawal_immediately(self):
        for level, expected in ((0, 'network_unsettled'), (1, 'network_unsettled'),
                                (2, 'network_limited'), (4, 'captive_portal')):
            calls = []

            def read(pointer, level=level):
                calls.append(1)
                pointer._obj.ConnectivityLevel = level
                return 0

            with self.subTest(level=level):
                self.assertEqual(self._observer(read)._sample(), expected)
                self.assertEqual(len(calls), 1)


class PreferencesAndControlHeldTests(HeldBase):
    def test_update_preferences_retries_and_preserves_unrelated_keys(self):
        path = profile.preferences_path(self.layout)
        path.write_text(json.dumps({'language': 'ru', 'platform_tray': {'icon': 'a.ico'}}), encoding='utf-8')
        flaky, calls = _flaky(path, Path.read_text, fail_times=1, when=lambda p, *a, **k: p == path)
        with patch.object(Path, 'read_text', flaky):
            saved = profile.update_preferences(self.layout, custom=1)
        self.assertEqual(calls['calls'], 2)
        self.assertEqual(saved['language'], 'ru')
        self.assertEqual(saved['platform_tray'], {'icon': 'a.ico'})
        self.assertEqual(saved['custom'], 1)


    def test_update_preferences_repairs_damaged_file(self):
        path = profile.preferences_path(self.layout)
        for damaged in (b'', b'\0' * 64, b'{"language": "r', b'[]', b'\xff\xfe'):
            with self.subTest(damaged=damaged):
                path.write_bytes(damaged)
                saved = profile.update_preferences(self.layout, language='de')
                self.assertEqual(saved['language'], 'de')
                self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['language'], 'de')


    def test_choices_reach_the_disk_before_they_get_their_name(self):
        # After a power cut an empty file would switch updates on again for somebody who had switched them off.
        for write, folder in ((profile._write_json, self.layout.data), (db.write_json, self.root / 'backups')):
            steps, sync, replace = [], os.fsync, os.replace
            with patch.object(os, 'fsync', lambda fd: (steps.append(('sync', os.fstat(fd).st_size > 0)), sync(fd))), \
                    patch.object(os, 'replace', lambda a, b: (steps.append('name'), replace(a, b))), \
                    patch.object(Path, 'replace', lambda a, b: (steps.append('name'), replace(a, b))):
                write(folder / 'choice.json', {'auto': False})
            self.assertEqual(steps, [('sync', True), 'name'])

    def test_write_json_retries_replace_and_unlink(self):
        path = self.layout.data / 'doc.json'
        flaky, calls = _flaky(path, os.replace, fail_times=1)
        with patch.object(os, 'replace', flaky):
            profile._write_json(path, {'ok': True})
        self.assertEqual(calls['calls'], 2)
        self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'ok': True})

        always_replace, _ = _flaky(path, os.replace, fail_times=99)
        flaky_unlink, unlink_calls = _flaky(path, Path.unlink, fail_times=1)
        with patch.object(os, 'replace', always_replace), patch.object(Path, 'unlink', flaky_unlink):
            with self.assertRaises(PermissionError):
                profile._write_json(path, {'ok': False})
        self.assertEqual(unlink_calls['calls'], 2)
        self.assertEqual(list(self.layout.data.glob('doc.json.*.tmp')), [])

    def test_control_load_json_retries_and_returns_fallback(self):
        path = self.layout.data / 'ctl.json'
        path.write_text('{"pid": 7}', encoding='utf-8')
        flaky, calls = _flaky(path, Path.read_text, fail_times=1, when=lambda p, *a, **k: p == path)
        with patch.object(Path, 'read_text', flaky):
            self.assertEqual(control._load_json(path, None), {'pid': 7})
        self.assertEqual(calls['calls'], 2)

        always, calls = _flaky(path, Path.read_text, fail_times=99, when=lambda p, *a, **k: p == path)
        with patch.object(Path, 'read_text', always):
            self.assertIsNone(control._load_json(path, None))
        self.assertEqual(calls['calls'], 3)


class UpdatesDesktopHeldTests(HeldBase):
    def test_load_retries_read_pointer_and_preserves_highest(self):
        path = self.layout.data / updates.STATE_NAME
        state = dict(enabled=True, checked_at=10, catalog=None, remote=False, remote_at=None, highest='3.5.0')
        path.write_text(json.dumps(state), encoding='utf-8')
        flaky, calls = _flaky(path, check._read_pointer, fail_times=1)
        with patch.object(check, '_read_pointer', flaky):
            self.assertEqual(updates._load(path)['highest'], '3.5.0')
        self.assertEqual(calls['calls'], 2)

        always, calls = _flaky(path, check._read_pointer, fail_times=99)
        with patch.object(check, '_read_pointer', always):
            self.assertEqual(updates._load(path)['highest'], '')
            with self.assertRaises(check.Refusal) as caught:
                updates._load(path, strict=True)
        self.assertEqual(str(caught.exception), 'invalid_update_history')
        self.assertEqual(calls['calls'], 6)


class ArtifactsAndExchangeHeldTests(HeldBase):
    def _plan(self, name='case'):
        case = self.root / name
        data = case / 'data'
        data.mkdir(parents=True, exist_ok=True)
        layout = profile.Layout(data, case / 'cache', case / 'logs', 'per-user', data, 'test')
        with closing(sqlite3.connect(data / 'proxies.sqlite3')) as conn:
            conn.execute('PRAGMA user_version = 3')
            conn.commit()
        installed = case / 'bin' / 'app'
        installed.parent.mkdir(parents=True)
        installed.write_bytes(b'old build')
        download = case / 'dl' / 'app'
        download.parent.mkdir(parents=True)
        download.write_bytes(b'new build')
        manifest = dict(version='2.3.0', url='https://example.invalid/app',
                        sha256=profile.sha256_file(download), size=download.stat().st_size)
        return artifacts.plan_update(layout, manifest, download, executable=installed,
                                     platform='linux', now=1_700_000_000)

    def test_apply_and_rollback_retry_replace(self):
        plan = self._plan('retry')
        flaky, calls = _flaky(plan.target, os.replace, fail_times=1, when=lambda s, d: Path(d) == plan.target)
        with patch.object(os, 'replace', flaky):
            applied = artifacts.apply_update(plan, execute=True)
        self.assertTrue(applied.ok, applied.errors)
        self.assertEqual(calls['calls'], 2)

        flaky_rb, calls_rb = _flaky(plan.layout.data, os.replace, fail_times=1,
                                    when=lambda s, d: Path(s) == plan.layout.data)
        with patch.object(os, 'replace', flaky_rb):
            rolled = artifacts.rollback(plan, execute=True)
        self.assertTrue(rolled.rolled_back, rolled.errors)
        self.assertEqual(calls_rb['calls'], 2)

    def test_apply_rollback_and_restore_program_fail_on_persistent_error(self):
        plan = self._plan('apply_fail')
        always, calls = _flaky(plan.target, os.replace, fail_times=99, when=lambda s, d: Path(d) == plan.target)
        with patch.object(os, 'replace', always):
            applied = artifacts.apply_update(plan, execute=True)
        self.assertFalse(applied.applied)
        self.assertEqual(calls['calls'], 3)

        plan = self._plan('rb_fail')
        self.assertTrue(artifacts.apply_update(plan, execute=True).ok)
        always_rb, calls_rb = _flaky(plan.layout.data, os.replace, fail_times=99,
                                     when=lambda s, d: Path(s) == plan.layout.data)
        with patch.object(os, 'replace', always_rb):
            rolled = artifacts.rollback(plan, execute=True)
        self.assertFalse(rolled.rolled_back)
        self.assertEqual(calls_rb['calls'], 3)

        previous = plan.target.with_name(plan.target.name + '.previous')
        flaky_rp, calls_rp = _flaky(plan.target, os.replace, fail_times=1)
        with patch.object(os, 'replace', flaky_rp):
            self.assertTrue(artifacts._restore_program(plan.target, previous))
        self.assertEqual(calls_rp['calls'], 2)
        always_rp, _ = _flaky(plan.target, os.replace, fail_times=99)
        with patch.object(os, 'replace', always_rp):
            self.assertFalse(artifacts._restore_program(plan.target, previous))

    def test_exchange_restore_and_swap_undo_retry_unlink(self):
        folder = self.root / 'prog'
        folder.mkdir()
        target = folder / (self_install.GUI if sys.platform == 'win32' else 'app')
        place = self_install.Installation('windows-portable' if sys.platform == 'win32' else 'appimage',
                                          target, 'x')
        exchange = self_install.Exchange(place, '9.1.0')
        old = exchange.stage / self_install.OLD
        old.mkdir(parents=True)
        (old / target.name).write_bytes(b'old')
        aside = exchange.stage / (target.name + '.new')
        aside.write_bytes(b'stale')

        flaky, calls = _flaky(aside, Path.unlink, fail_times=1, when=lambda p, *a, **k: p == aside)
        with patch.object(Path, 'unlink', flaky):
            self.assertTrue(exchange.restore())
        self.assertEqual(calls['calls'], 2)

        (old / target.name).write_bytes(b'old')
        aside.write_bytes(b'stale')
        always, calls = _flaky(aside, Path.unlink, fail_times=99, when=lambda p, *a, **k: p == aside)
        with patch.object(Path, 'unlink', always):
            self.assertFalse(exchange.restore())
        self.assertEqual(calls['calls'], 3)

        fresh = folder / 'fresh'
        target.unlink()
        new = exchange.stage / 'fresh'
        new.write_bytes(b'new')
        exchange._swap(new, fresh)
        flaky_u, calls_u = _flaky(fresh, Path.unlink, fail_times=1, when=lambda p, *a, **k: p == fresh)
        with patch.object(Path, 'unlink', flaky_u):
            exchange.undo()
        self.assertEqual(calls_u['calls'], 2)
        self.assertFalse(fresh.exists())

        exchange.stage.mkdir(parents=True, exist_ok=True)
        new.write_bytes(b'new')
        exchange._swap(new, fresh)
        always_u, calls_u = _flaky(fresh, Path.unlink, fail_times=99, when=lambda p, *a, **k: p == fresh)
        with patch.object(Path, 'unlink', always_u):
            exchange.undo()
        self.assertEqual(calls_u['calls'], 3)
        self.assertTrue(fresh.exists())
        self.assertTrue(exchange.stage.exists())


class VersionNoticeHeldTests(HeldBase):
    def test_load_retries_stat_and_returns_empty_on_persistent_error(self):
        path = self.layout.data / version_notice.STATE_NAME
        saved = dict(schema=1, enabled=True, checked_at=500, version='3.10.0', notes='hi', skipped_version='3.10.0')
        path.write_text(json.dumps(saved), encoding='utf-8')
        flaky, calls = _flaky(path, Path.stat, fail_times=1, when=lambda p, **k: p == path)
        with patch.object(Path, 'stat', flaky):
            self.assertEqual(version_notice._load(path), saved)
        self.assertEqual(calls['failed'], 1)

        always, calls = _flaky(path, Path.stat, fail_times=99, when=lambda p, **k: p == path)
        with patch.object(Path, 'stat', always):
            loaded = version_notice._load(path)
        self.assertEqual(calls['failed'], 3)
        self.assertFalse(loaded['enabled'])
        self.assertEqual(loaded['skipped_version'], '')


if __name__ == '__main__':
    unittest.main()
