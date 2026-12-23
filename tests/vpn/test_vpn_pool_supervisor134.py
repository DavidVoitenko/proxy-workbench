"""One real in-memory desk with a synthetic already running private controller."""
from concurrent.futures import ThreadPoolExecutor
import threading
import time
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.proxies.own import check as personal_check
from proxy_workbench.vpn.controller import UpdateStatus
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.personal import MAX_AGE
from proxy_workbench.vpn.pool_update import PoolStopRequired, PoolSupervisor
from tests.vpn import test_vpn_pool_update as fixture


class SupervisorTests(unittest.TestCase):
    setUp = fixture.RefreshTests.setUp
    record = fixture.RefreshTests.record
    approve = fixture.RefreshTests.approve

    def prepare(self, interval=60):
        self.stopped = threading.Event()
        self.stop = Mock(side_effect=self.stopped.set)
        self.watch = PoolSupervisor(self.pool, self.controller, stop_session=self.stop, interval=interval)
        self.addCleanup(self.watch.close)

    def start(self, interval=60):
        self.approve(self.first, self.second)
        self.exits = self.pool.resolve()
        self.controller.verify_provider.return_value = True
        self.prepare(interval)
        self.watch.start()
        self.assertEqual(self.watch.status(), dict(state='running', members=2, reason='', updates=0))

    def wait_count(self, members):
        end = time.monotonic() + 3
        while self.watch.status()['members'] != members and time.monotonic() < end:
            time.sleep(.005)
        self.assertEqual(self.watch.status()['members'], members)

    def assert_stopped(self, reason='pool_stop_required', updates=0):
        self.assertTrue(self.stopped.wait(3))
        self.watch.close()
        self.watch.changed()
        self.stop.assert_called_once_with()
        self.assertEqual(self.watch.status(), dict(state='stopped', reason=reason, members=0, updates=updates))
        with self.assertRaises(PoolStopRequired):
            self.watch.start()
        with self.assertRaisesRegex(VpnError, '^approval_required$'):
            self.pool.resolve()

    def test_requires_confirmation_and_exact_starting_composition(self):
        for approved in (False, True):
            with self.subTest(approved=approved):
                if approved:
                    self.approve(self.first, self.second)
                self.prepare()
                self.controller.verify_provider.return_value = False
                with self.assertRaisesRegex(PoolStopRequired, '^pool_stop_required$') as error:
                    self.watch.start()
                self.assertIsNone(error.exception.__context__)
                self.assert_stopped()
        self.controller.verify_provider.assert_called_once()
        self.controller.provider_ids.assert_not_called()
        self.controller.replace.assert_not_called()

    def test_controller_cannot_confirm_with_ids_alone_or_a_truthy_value(self):
        for reply in (None, 1, 'verified'):
            with self.subTest(reply=reply):
                self.approve(self.first, self.second)
                self.controller.provider_ids.return_value = tuple(sorted(e.id for e in self.pool.resolve()))
                self.controller.verify_provider.return_value = reply
                self.prepare()
                with self.assertRaises(PoolStopRequired):
                    self.watch.start()
                self.assert_stopped()
        self.controller.provider_ids.assert_not_called()
        self.controller.replace.assert_not_called()

    def test_no_idle_writes_then_timer_expires_members_without_notifications(self):
        self.start(.02)
        with self.assertRaises(PoolStopRequired):
            self.watch.start()
        self.watch.changed()
        self.now += MAX_AGE - 90
        self.wait_count(1)
        self.controller.replace.assert_called_once_with(self.exits[1:])
        self.now += 60
        self.assert_stopped(updates=1)
        self.controller.replace.assert_called_once_with(self.exits[1:])

    def test_recovery_never_rejoins_and_reapproval_cannot_replace_the_session(self):
        self.start()
        self.record(self.first, 'timeout', 'proxy_timeout')
        self.watch.changed()
        self.wait_count(1)
        self.record(self.first)
        checked = threading.Event()
        original = self.pool._available

        def inspect(selected):
            result = original(selected)
            checked.set()
            return result

        with patch.object(self.pool, '_available', side_effect=inspect), patch.object(
                self.desk._session, 'get', side_effect=AssertionError('idle password lookup')):
            self.watch.changed()
            self.assertTrue(checked.wait(3))
            with self.desk.lock:
                self.assertEqual(self.watch.status()['members'], 1)
        self.approve(self.first, self.second)
        self.watch.changed()
        self.assert_stopped(updates=1)
        self.controller.replace.assert_called_once_with(self.exits[1:])

    def test_site_errors_and_unknown_checks_stop_without_changing_provider(self):
        for sample in ({'status': 403}, {'status': 429}, {'proxy_status': 429}, {'status': 503}, {}):
            with self.subTest(sample=sample):
                self.record(self.first)
                self.start()
                self.record(self.first, *personal_check._outcome(sample, None, {}, None))
                self.watch.changed()
                self.assert_stopped()
        self.controller.replace.assert_not_called()

    def test_controller_failure_never_repeats_or_exposes_error(self):
        for outcome in (UpdateStatus.ROLLED_BACK, None, RuntimeError('private-one@first.invalid')):
            with self.subTest(outcome=type(outcome)):
                self.record(self.first)
                self.start()
                self.controller.replace.reset_mock()
                self.controller.replace.side_effect = [outcome]
                self.record(self.first, 'failed', 'proxy_error')
                for _ in range(10):
                    self.watch.changed()
                self.assert_stopped()
                self.controller.replace.assert_called_once_with(self.exits[1:])

    def test_revocation_and_new_approval_during_controller_write(self):
        self.start()
        entered, release = threading.Event(), threading.Event()

        def delayed(exits):
            entered.set()
            release.wait(5)
            return UpdateStatus.APPLIED

        self.controller.replace.side_effect = delayed
        self.record(self.first, 'failed', 'proxy_error')
        self.watch.changed()
        try:
            self.assertTrue(entered.wait(3))
            self.pool.revoke()
            self.approve(self.other)
            self.watch.changed()
        finally:
            release.set()
        self.assert_stopped()
        self.controller.replace.assert_called_once_with(self.exits[1:])

    def test_close_during_vault_read_stops_immediately_without_a_late_write(self):
        self.start()
        entered, release = threading.Event(), threading.Event()
        original = self.desk._session.get
        reader = []

        def delayed(ref):
            reader.append(threading.current_thread())
            entered.set()
            release.wait(5)
            return original(ref)

        with patch.object(self.desk._session, 'get', side_effect=delayed), ThreadPoolExecutor(4) as executor:
            self.record(self.first, 'failed', 'proxy_error')
            self.watch.changed()
            try:
                self.assertTrue(entered.wait(3))
                calls = [executor.submit(self.watch.close) for _ in range(4)]
                for result in calls:
                    result.result(timeout=1)
                self.assertTrue(self.stopped.is_set())
            finally:
                release.set()
            reader[0].join(3)
            self.assertFalse(reader[0].is_alive())
        self.assert_stopped('closed')
        self.controller.replace.assert_not_called()

    def test_passed_label_without_a_check_time_is_not_proof_of_expiry(self):
        self.start()
        with self.desk.lock:
            self.desk._db['session'].execute('UPDATE personal SET checked_at=NULL WHERE id=?', (self.first['id'],))
        self.watch.changed()
        self.assert_stopped()
        self.controller.replace.assert_not_called()

    def test_close_while_controller_is_waiting_discards_late_success(self):
        self.start()
        entered, release = threading.Event(), threading.Event()
        writer = []

        def replace(exits):
            writer.append(threading.current_thread())
            entered.set()
            release.wait(5)
            return UpdateStatus.APPLIED

        self.controller.replace.side_effect = replace
        self.record(self.first, 'failed', 'proxy_error')
        self.watch.changed()
        with ThreadPoolExecutor(1) as executor:
            try:
                self.assertTrue(entered.wait(3))
                executor.submit(self.watch.close).result(timeout=1)
                self.assert_stopped('closed')
            finally:
                release.set()
        writer[0].join(3)
        self.assertFalse(writer[0].is_alive())
        self.assert_stopped('closed')
        self.controller.replace.assert_called_once_with(self.exits[1:])

    def test_close_while_checking_starting_provider_never_launches_watcher(self):
        self.approve(self.first, self.second)
        expected = self.pool.resolve()
        self.prepare()
        entered, release = threading.Event(), threading.Event()

        def verify_provider(exits):
            entered.set()
            release.wait(5)
            return exits == expected

        self.controller.verify_provider.side_effect = verify_provider
        with ThreadPoolExecutor(2) as executor:
            start = executor.submit(self.watch.start)
            try:
                self.assertTrue(entered.wait(3))
                executor.submit(self.watch.close).result(timeout=1)
                self.assert_stopped('closed')
            finally:
                release.set()
            with self.assertRaises(PoolStopRequired):
                start.result(timeout=3)
        self.controller.replace.assert_not_called()
        self.assert_stopped('closed')

    def test_invalid_timer_never_starts(self):
        for delay in (-1, 0, False, '1', float('nan'), float('inf')):
            with self.assertRaises(VpnError):
                PoolSupervisor(self.pool, self.controller, stop_session=lambda: None, interval=delay)
