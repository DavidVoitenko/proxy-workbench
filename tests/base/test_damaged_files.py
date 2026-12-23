"""A spoiled file of the data folder must not keep the application closed."""
from contextlib import closing
from pathlib import Path
import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest import mock

from proxy_workbench.proxies.sources import collection_store
from proxy_workbench.base import damaged_files, maintenance
from proxy_workbench.desktop import host as desktop
from proxy_workbench.web import app as gui


class DamagedFilesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name).resolve()
        self.base, self.settings = self.data / 'proxies.sqlite3', self.data / 'gui-settings.json'

    def names(self, pattern):
        return [item.read_bytes() for item in sorted(self.data.glob(pattern))]

    def test_a_spoiled_database_is_put_aside_and_the_application_opens(self):
        collection_store.open_db(self.base).close()
        good = self.base.read_bytes()
        for name, raw in (('cut', good[:len(good) // 2]), ('zeros', bytes(5000)), ('text', b'[1, 2]' * 500)):
            with self.subTest(name):
                for old in self.data.glob('proxies*'):
                    old.unlink()
                self.base.write_bytes(raw)
                app = gui.App(self.data)
                self.addCleanup(app.close)
                self.assertEqual(app.state()['damaged_files'], ['proxies.sqlite3'])
                app.close()
                self.assertEqual(self.names('proxies.damaged-*.sqlite3'), [raw])
                collection_store.open_db(self.base).close()
                self.assertEqual(damaged_files.put_aside(self.data), [])

    def test_a_good_or_busy_or_strange_database_stays(self):
        self.assertEqual(damaged_files.put_aside(self.data), [])
        with closing(collection_store.open_db(self.base)) as connection:
            connection.execute('BEGIN EXCLUSIVE')
            self.assertEqual(damaged_files.put_aside(self.data), [])
        with closing(sqlite3.connect(self.base)) as connection:
            connection.execute('PRAGMA journal_mode=DELETE')
            connection.execute('BEGIN EXCLUSIVE')
            self.assertEqual(damaged_files.put_aside(self.data), [])
            connection.execute('PRAGMA user_version=999')
            connection.commit()
        self.assertEqual(damaged_files.put_aside(self.data), [])
        self.base.write_bytes(bytes(5000))
        with maintenance.exclusive_lock(self.data / 'workbench.lock'):
            self.assertEqual(damaged_files.put_aside(self.data), [])
        self.assertEqual(self.names('*damaged*'), [])

    def test_spoiled_settings_become_the_usual_ones(self):
        for raw in (b'{"targets": [', bytes(100), b'[]', b'', b'\xef\xbb\xbf{}', '{"a": 1}'.encode('utf-16')):
            with self.subTest(raw[:4]):
                for old in self.data.glob('gui-settings*'):
                    old.unlink()
                self.settings.write_bytes(raw)
                app = gui.App(self.data)
                self.addCleanup(app.close)
                self.assertTrue(app.settings()['targets'])
                app.close()
                self.assertEqual(self.names('gui-settings.damaged-*.json'), [raw])
        self.settings.write_text(json.dumps(dict(settings_version=99)))
        self.assertEqual(damaged_files.put_aside(self.data), [])

    def test_a_document_of_another_kind_counts_as_missing(self):
        for name in ('gui-job.json', 'gui-progress.json', 'gui-history.json', 'gui-views.json', 'gui-sources.json',
                     'sources-report.json', 'gui-annotations.json'):
            (self.data / name).write_text('{"a": 1}' if name == 'gui-sources.json' else '[1, 2]')
        app = gui.App(self.data)
        self.addCleanup(app.close)
        self.assertEqual((app.state()['job'], app.state()['progress']), ({}, {}))

    def test_copies_of_the_core_left_by_a_crash_disappear(self):
        from proxy_workbench.vpn.wireguard import port_windows as wireguard_port_windows
        for name, age in (('pwb-wg-aaaaaaaa', 7200), ('pwb-wg-used0000', 7200), ('pwb-wg-fresh000', 5), ('other', 7200)):
            folder = self.data / name
            (folder / 'member-one').mkdir(parents=True)
            (folder / 'core.exe').write_bytes(b'core')
            os.utime(folder, (time.time() - age,) * 2)
        unlink = Path.unlink

        def in_use(path, **options):
            if 'used' in str(path):
                raise PermissionError
            unlink(path, **options)
        with mock.patch.object(Path, 'unlink', in_use):
            wireguard_port_windows.sweep(self.data)
        self.assertEqual(sorted(item.name for item in self.data.iterdir()),
                         ['other', 'pwb-wg-fresh000', 'pwb-wg-used0000'])
        self.assertTrue((self.data / 'pwb-wg-used0000' / 'core.exe').exists())


class SecondLaunchTests(unittest.TestCase):
    def test_an_impatient_second_launch_waits_for_the_first_one(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder).resolve()
            layout = desktop.resolve_layout({'HOME': folder, desktop.DATA_ENV: str(data)})
            host = desktop.DesktopHost(layout, ['--no-browser'], tray=False)
            answers = [dict(ok=False), dict(ok=False), dict(ok=True, url='http://127.0.0.1:5/')]
            running = desktop.Instance(pid=1, control='unix://x', token='t')
            with mock.patch.object(host, 'running_instance', side_effect=[None, running, running, running]), \
                    mock.patch.object(desktop, 'control_request', side_effect=answers) as asked, \
                    mock.patch.object(desktop, 'published_url', return_value=''), \
                    mock.patch.object(host, 'claim', return_value=False), mock.patch.object(desktop.time, 'sleep'):
                self.assertEqual(host.forward(), 0)
            self.assertEqual(asked.call_count, 3)
            with mock.patch.object(desktop, 'START_WAIT_S', 0), \
                    mock.patch.object(host, 'running_instance', return_value=None):
                self.assertEqual(host.forward(), 2)     # Nobody has answered: the person is told so.

    def test_a_launch_during_the_end_of_the_first_copy_takes_its_place(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder).resolve()
            layout = desktop.resolve_layout({'HOME': folder, desktop.DATA_ENV: str(data)})
            first, second = (desktop.DesktopHost(layout, ['--no-browser'], tray=False) for _ in range(2))
            self.assertTrue(first.claim())
            self.addCleanup(first.release)
            self.assertFalse(second.claim())
            first._quitting = True
            closing = threading.Timer(.6, first.release)
            closing.start()
            self.addCleanup(closing.join)
            # With a tray icon the page of the first copy still answers for a while.
            with mock.patch.object(desktop, 'published_url', return_value='http://127.0.0.1:5/'):
                self.assertEqual(second.forward(), -1)
            try:
                self.assertEqual(second.running_instance().token, second.token)
            finally:
                second.release()                # Windows removes no folder with an open lock in it.


if __name__ == '__main__':
    unittest.main()
