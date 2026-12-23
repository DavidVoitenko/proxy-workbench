"""The gallery waits only for transient writer contention, before opening for writes."""
from contextlib import closing, contextmanager
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.integrations.gallery import profiles as gallery
from proxy_workbench.proxies.checks import profiles
from proxy_workbench.proxies.jobs import schedule_runtime
from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.base.maintenance import exclusive_lock
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


class GalleryContention(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.object(version_notice.VersionNotice, 'start'):
            server = self.enterContext(closing(ServerFixture(self.home)))
        self.app, self.client = server.app, server.client
        self.app.personal._factory = lambda: None
        self.route = '/api/profile-gallery'
        listing = self.client.post(self.route, json={'action': 'list'}).json()
        item = next(row for row in listing['items'] if row['id'] == 'demo-status-page')
        self.request = dict(action='install', id=item['id'], sha256=item['sha256'], confirm=True)

    def install(self, status=200):
        response = self.client.post(self.route, json=self.request)
        self.assertEqual(response.status_code, status, response.text[:100])
        self.assertNotIn(str(self.home), response.text)
        return response.json()

    def profiles(self):
        with closing(db.connect(self.home / db.DB_FILENAME, read_only=True)) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM job').fetchone()[0], 0)
            return profiles.ProfileStore(conn).list()

    @contextmanager
    def idle_tick(self, on_collision=None):
        # Hold a real, otherwise idle scheduler tick at the boundary between
        # finishing its DB work and releasing workbench.lock. No arbitrary sleep.
        scheduler = schedule_runtime.ScheduleRuntime(self.home)
        original_tick = scheduler._tick
        original_lock = self.app.data_lock
        ready, release = threading.Event(), threading.Event()
        collisions = []
        reports = []

        def hold(**options):
            report = original_tick(**options)
            reports.append(report)
            ready.set()
            release.wait(5)
            return report

        @contextmanager
        def lock():
            try:
                with original_lock():
                    yield
            except RuntimeError as error:
                if isinstance(error.__cause__, OSError):
                    collisions.append(True)
                    if on_collision:
                        on_collision()
                    release.set()
                raise

        with patch.object(scheduler, '_tick', side_effect=hold), patch.object(self.app, 'data_lock', lock):
            worker = threading.Thread(target=scheduler.tick)
            worker.start()
            try:
                self.assertTrue(ready.wait(5))
                self.assertEqual(reports[0]['schedules'], 0)
                self.assertFalse(reports[0]['submitted'])
                self.assertFalse(self.app.running())
                yield
            finally:
                release.set()
                worker.join(5)
            self.assertFalse(worker.is_alive())
            self.assertTrue(collisions)

    def test_idle_scheduler_overlap_allows_first_install_and_read_only_reuse(self):
        with self.idle_tick(), patch.object(gallery, '_write_install', wraps=gallery._write_install) as write:
            created = self.install()
            self.assertEqual(created['action'], 'create')
            self.assertEqual(self.install(), dict(created, action='reuse'))
            write.assert_called_once()
        self.assertEqual(len(self.profiles()), 1)

    def test_change_during_wait_rejects_the_original_confirmation(self):
        folder = self.home / 'fixture'
        folder.mkdir()
        target = folder / 'demo-status-page.json'
        content = (gallery.DEFAULT_GALLERY / target.name).read_bytes()
        target.write_bytes(content)
        with patch.object(gallery, 'DEFAULT_GALLERY', folder), self.idle_tick(lambda: target.write_bytes(content+b' ')), \
                patch.object(gallery, '_write_install') as write:
            self.assertEqual(self.install(409)['code'], 'changed')
            write.assert_not_called()
        self.assertFalse(self.profiles())

    def test_active_measurement_and_persistent_lock_never_open_the_writer(self):
        with patch.object(self.app, 'writable_connection') as writer:
            with patch.object(self.app, 'running', return_value=True), patch.object(self.app, 'data_lock') as lock:
                self.assertEqual(self.install(409)['code'], 'unavailable')
                lock.assert_not_called()
            with exclusive_lock(self.home / 'workbench.lock'):
                self.assertEqual(self.install(409)['code'], 'unavailable')
            writer.assert_not_called()
        self.assertFalse((self.home / db.DB_FILENAME).exists())

    def test_a_job_started_during_the_wait_prevents_writing(self):
        with patch.object(self.app, 'running', return_value=False) as busy:
            def activate():
                busy.return_value = True
            with self.idle_tick(activate), patch.object(gallery, '_write_install') as write:
                self.assertEqual(self.install(409)['code'], 'unavailable')
                write.assert_not_called()
        self.assertFalse(self.profiles())

    def test_broken_database_and_uncertain_write_are_not_retried(self):
        path = self.home / db.DB_FILENAME
        path.write_bytes(b'not a database')
        with patch.object(gallery, '_write_install') as write:
            self.assertEqual(self.install(409)['code'], 'unavailable')
            write.assert_not_called()
        self.assertEqual(path.read_bytes(), b'not a database')

    def test_exception_after_commit_never_repeats_write(self):
        original = gallery._write_install
        def fail_after_write(*args):
            original(*args)
            raise RuntimeError('unavailable') from BlockingIOError(11, 'transient')
        with patch.object(gallery, '_write_install', side_effect=fail_after_write) as write:
            self.assertEqual(self.install(409)['code'], 'unavailable')
            write.assert_called_once()
        self.assertEqual(len(self.profiles()), 1)
        self.assertEqual(self.install()['action'], 'reuse')
