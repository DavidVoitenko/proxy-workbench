"""One private service across loopback Desktop restarts and interrupted saves."""
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.sites import owner_fetch_pause as storage
from tests.project import test_feedback178
from tests.sites import test_owner_har183, test_owner_pause177
from tests.sites.test_owner_fetch_gui import ORIGIN, REQUEST, ROUTE


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class OwnerDelay(unittest.TestCase):
    setUp = test_owner_pause177.OwnerPause.setUp
    desktop = test_owner_pause177.OwnerPause.desktop
    paused = test_owner_pause177.OwnerPause.paused
    receipt = test_feedback178.Feedback.receipt

    def unavailable(self, response, wait=None):
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {'code': 'pause_unavailable'})
        self.assertEqual(response.headers.get('Retry-After'), wait)

    def test_partial_save_then_restart_and_resume_at_exact_expiry(self):
        self.send.side_effect = [httpx.Response(503, headers={'Retry-After': '195'}), httpx.Response(403)]
        with self.desktop() as client, patch.object(storage, '_publish', side_effect=OSError('private-marker')):
            self.unavailable(client.post(ROUTE, json=REQUEST), '195')
        journal, = (self.home / '.owner-fetch').iterdir()
        self.assertRegex(journal.name, r'^[0-9a-f]{64}\.pending$')
        self.assertEqual(journal.stat().st_mode & 0o777, 0o600)
        self.assertEqual(journal.read_bytes(), b'1800000195.25\n')
        self.clock.sleep(194.875)
        with self.desktop() as client:
            self.paused(client, 1)
            self.assertFalse(journal.exists())
            self.ready.assert_called_once()
            self.send.assert_awaited_once()
            self.clock.sleep(.125)
            self.assertEqual(client.post(ROUTE, json=REQUEST).json()['status'], 403)
        self.assertEqual(self.send.await_count, 2)

    def test_failed_report_survives_restart_and_longer_concurrent_deadline_wins(self):
        with patch.dict(os.environ, PROXY_WORKBENCH_FETCH_FEEDBACK='1'), self.desktop() as client:
            report = self.receipt(client)
            with patch.object(storage, '_publish', side_effect=OSError):
                self.unavailable(client.post(ROUTE, json=report), '300')
        with self.desktop() as client:
            self.paused(client, 300)
        self.clock.sleep(300)
        self.send.return_value = httpx.Response(429, headers={'Retry-After': '65'})
        with self.desktop() as client, patch.object(storage, '_publish', side_effect=OSError):
            self.unavailable(client.post(ROUTE, json=REQUEST), '65')
        storage.deadline(self.home, ORIGIN, extend_to=self.clock.now + 900)
        with self.desktop() as client:
            self.paused(client, 900)
        self.assertEqual(self.send.await_count, 2)

    def test_no_contact_if_reservation_fails(self):
        with self.desktop() as client, patch.object(storage.os, 'pwrite', side_effect=OSError):
            self.unavailable(client.post(ROUTE, json=REQUEST))
        self.ready.assert_not_called()
        self.send.assert_not_awaited()

    def test_unrecoverable_deadline_stops_traffic_even_after_restart(self):
        write = os.pwrite

        def fail_deadline(fd, raw, offset):
            if raw != b'?\n':
                raise OSError('private-marker')
            return write(fd, raw, offset)

        self.send.return_value = httpx.Response(503, headers={'Retry-After': '175'})
        with self.desktop() as client, patch.object(storage.os, 'pwrite', side_effect=fail_deadline):
            self.unavailable(client.post(ROUTE, json=REQUEST), '175')
            self.unavailable(client.post(ROUTE, json=REQUEST), '175')
        self.clock.sleep(3600)
        with self.desktop() as client:
            self.unavailable(client.post(ROUTE, json=REQUEST))
        self.ready.assert_called_once()
        self.send.assert_awaited_once()

    def test_active_reservation_is_busy_then_the_refusal_applies(self):
        # The GUI has its own single-instance lock. Model another writer
        # holding this origin while the real route handles a submission.
        with self.desktop() as client:
            with storage.reserve(self.home, ORIGIN) as save:
                busy = client.post(ROUTE, json=REQUEST)
                self.assertEqual((busy.status_code, busy.json()), (409, {'code': 'busy'}))
                save(self.clock.now + 310)
            self.paused(client, 310)
        self.ready.assert_not_called()
        self.send.assert_not_awaited()

    def test_unsafe_pending_link_blocks_recovery(self):
        with self.desktop() as client:
            with storage.reserve(self.home, ORIGIN):
                journal, = (self.home / '.owner-fetch').iterdir()
            target = self.home / 'private-marker'
            target.write_bytes(b'1800000300.25\n')
            target.chmod(0o600)
            journal.symlink_to(target)
            self.unavailable(client.post(ROUTE, json=REQUEST))
            self.assertTrue(journal.is_symlink())
            self.assertEqual(target.read_bytes(), b'1800000300.25\n')
        self.ready.assert_not_called()
        self.send.assert_not_awaited()


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX key storage')
class OwnerDelayCLI(unittest.TestCase):
    setUp = test_owner_har183.OwnerHarClient.setUp
    cli = test_owner_har183.OwnerHarClient.cli

    def test_failed_save_explains_wait_without_retry_or_har(self):
        self.server.answers = [(503, b'private-body-171')]
        storage.comparison_key(self.home / 'desktop')
        with patch.object(storage, '_publish', side_effect=OSError):
            error = self.cli(2, self.before)
        self.assertIn('Retry-After: 60 seconds', error)
        self.assertIn('even after restart', error)
        self.assertIn('disk space', error)
        self.assertIn('manual request', self.cli(2, self.after))
        self.assertFalse(self.before.exists() or self.after.exists())
        self.assertEqual((len(self.server.tunnels), len(self.server.requests)), (1, 1))
