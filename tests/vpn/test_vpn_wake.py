"""Desktop lifecycle on synthetic events and a disposable loopback subscription."""
import os
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx

from proxy_workbench.desktop import host as desktop
from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.wake import DeliveryGuard, interrupt
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


URL = '/api/personal/vpn-preview'


class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.guard = DeliveryGuard()
        self.close = Mock()

    def status(self):
        return self.guard.run({'action': 'status'}, lambda _: {})['delivery']

    def test_revision_and_explicit_confirmation_are_both_required(self):
        self.guard.interrupt('network', self.close)
        self.close.assert_called_once_with(permanent=False)
        old = self.status()['revision']
        self.guard.interrupt('network', self.close)
        new = self.status()['revision']
        self.assertNotEqual(old, new)
        for action in ('issue', 'renew', 'export', 'check', 'readiness'):
            with self.subTest(action=action):
                dispatch = Mock()
                body = dict(action=action, confirm=True)
                for stale in (body, dict(body, delivery_revision=old), dict(body, delivery_revision=True)):
                    with self.assertRaisesRegex(VpnError, 'preview_expired'):
                        self.guard.run(stale, dispatch)
                with self.assertRaisesRegex(VpnError, 'confirmation_required'):
                    self.guard.run(dict(body, delivery_revision=new, confirm=1), dispatch)
                dispatch.assert_not_called()
                request = dict(body, delivery_revision=new)
                self.guard.run(request, dispatch)
                dispatch.assert_called_once_with(body)
                self.assertEqual(request['delivery_revision'], new)

    def test_network_and_lock_cannot_end_sleep_or_disable_revocation(self):
        self.guard.interrupt('sleep', self.close)
        for event in ('network', 'vault-lock'):
            self.guard.interrupt(event, self.close)
            state = self.status()
            self.assertTrue(state['sleeping'])
            with self.assertRaisesRegex(VpnError, 'preview_expired'):
                self.guard.run(dict(action='issue', confirm=True, delivery_revision=state['revision']),
                               self.fail)
            revoke = dict(action='revoke-all', confirm=True)
            self.assertEqual(self.guard.run(revoke, dict), revoke)
        self.guard.interrupt('wake', self.close)
        self.assertFalse(self.status()['sleeping'])
        self.assertNotEqual(state['revision'], self.status()['revision'])

    def test_overlapping_events_do_not_reopen_delivery_or_reverse_their_order(self):
        started, release = threading.Event(), threading.Event()

        def slow_close(*, permanent):
            started.set()
            release.wait(5)

        worker = threading.Thread(target=self.guard.interrupt, args=('sleep', slow_close), daemon=True)
        worker.start()
        try:
            self.assertTrue(started.wait(2))
            self.guard.interrupt('wake', self.close)
            with self.assertRaisesRegex(VpnError, 'busy'):
                self.status()
        finally:
            release.set()
            worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.status()['reason'], 'wake')
        self.assertFalse(self.status()['sleeping'])

    def test_in_flight_result_is_discarded_before_waiting_close_finishes(self):
        for action in ('issue', 'export', 'status'):
            with self.subTest(action=action):
                guard, lock, notified = DeliveryGuard(), threading.Lock(), threading.Event()

                def close(*, permanent):
                    notified.set()
                    with lock:
                        pass

                app = SimpleNamespace(vpn_preview=SimpleNamespace(delivery=guard, close=close))
                worker = threading.Thread(target=interrupt, args=(app, 'network'), daemon=True)

                def dispatch(_):
                    worker.start()
                    self.assertTrue(notified.wait(2))
                    return {}

                with lock, self.assertRaisesRegex(VpnError, 'preview_expired'):
                    guard.run(dict(action=action, confirm=True), dispatch)
                worker.join(2)
                self.assertFalse(worker.is_alive())

    def test_failed_stop_blocks_delivery_until_retry_and_disabled_preview_is_inert(self):
        interrupt(None, 'sleep')
        interrupt(SimpleNamespace(vpn_preview=None), 'network')
        with self.assertRaises(OSError):
            self.guard.interrupt('network', Mock(side_effect=OSError()))
        with self.assertRaisesRegex(VpnError, 'busy'):
            self.guard.run(dict(action='issue', confirm=True), self.fail)
        self.guard.interrupt('wake', self.close)
        self.assertEqual(self.status()['reason'], 'wake')


class DesktopDeliveryTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with patch.dict(os.environ, PROXY_WORKBENCH_VPN_PREVIEW='1'):
            server = ServerFixture(home)
        self.addCleanup(server.close)
        self.client, self.app = server.client, server.app
        self.reader = self.enterContext(httpx.Client(timeout=15, trust_env=False))
        desk = self.app.personal
        desk._factory = lambda: None
        plan = desk.handle('preview', dict(text='http://owner.invalid:8080'))
        row = desk.handle('import', dict(ticket=plan['ticket'], storage='session', provider='Test'))['items'][0]
        conn, now = desk._db['session'], time.time()
        self.assertTrue(personal_history.record(conn, row['id'], row['revision'],
                                                'https://service.invalid/ready', 'passed', 10., now))
        conn.execute("UPDATE personal SET checked_at=?,status='passed',latency_ms=10 WHERE id=?", (now, row['id']))
        self.issue = dict(action='issue', selection=[{k: row[k] for k in ('id', 'storage', 'revision')}],
                          confirm=True, format='links', minutes=10,
                          include_credentials=False, confirm_credentials=False)
        self.enterContext(patch.object(desktop, 'journal'))
        self.enterContext(patch.object(desktop, 'network_fingerprint', return_value=()))
        self.enterContext(patch.object(desktop, 'mark_jobs_suspended', return_value=dict(jobs=[], errors=[])))
        self.enterContext(patch.object(desktop, 'close_job_sleeps', return_value={}))
        layout = desktop.Layout(home, home / 'cache', home / 'logs', 'checkout', home, 'test')
        host = desktop.DesktopHost(layout, platform='darwin', tray=False)
        host.app = self.app
        host.tick_after_wake = Mock(return_value={})
        self.observer = desktop.PlatformObserver(host.on_sleep, host.on_wake, host.on_network)

    def post(self, body, expected=200):
        response = self.client.post(URL, json=body)
        self.assertEqual(response.status_code, expected)
        return response.json()

    def stopped(self, url, reason):
        status = self.post(dict(action='status'))
        self.assertEqual(status['delivery']['reason'], reason)
        self.assertFalse(status['devices']['listening'])
        self.assertEqual(status['devices']['served'], [])
        self.assertNotIn('pwg_', str(status))
        with self.assertRaises(httpx.ConnectError):
            self.reader.get(url)
        return status['delivery']['revision']

    def test_sleep_wake_and_vault_lock_close_links_and_require_new_confirmation(self):
        url = self.post(self.issue)['url']
        self.assertEqual(self.reader.get(url).status_code, 200)
        self.observer.native_event('sleep')
        asleep = self.stopped(url, 'sleep')
        self.assertEqual(self.post(dict(self.issue, delivery_revision=asleep), 409)['code'], 'preview_expired')
        self.observer.native_event('wake')
        awake = self.stopped(url, 'wake')
        self.assertNotEqual(awake, asleep)
        self.assertEqual(self.post(self.issue, 409)['code'], 'preview_expired')
        renewed = dict(self.issue, delivery_revision=awake)
        new = self.post(renewed)['url']
        self.assertNotEqual(new, url)
        self.assertEqual(self.reader.get(new).status_code, 200)
        self.assertEqual(self.client.post('/api/personal/vault-lock', json={}).status_code, 200)
        self.stopped(new, 'vault-lock')
        self.assertEqual(self.post(renewed, 409)['code'], 'preview_expired')

    def test_first_native_report_is_baseline_then_network_and_unpaired_wake_revoke(self):
        url = self.post(self.issue)['url']
        self.observer.native_event('network', dict(status='satisfied'))
        self.assertEqual(self.reader.get(url).status_code, 200)
        self.observer.native_event('network', dict(status='unsatisfied'))
        revision = self.stopped(url, 'network')
        new = self.post(dict(self.issue, delivery_revision=revision))['url']
        self.observer.native_event('wake')
        self.stopped(new, 'wake')
