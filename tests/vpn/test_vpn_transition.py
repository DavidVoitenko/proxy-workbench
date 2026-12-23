"""Loopback requests racing a desktop interrupt, using independent GUI sessions."""
from concurrent.futures import ThreadPoolExecutor
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.vpn.wake import DeliveryGuard
from tests.vpn import test_vpn_wake as wake


class GuardTests(unittest.TestCase):
    def test_listener_remains_blocked_until_all_stops_finish_and_sleep_ends(self):
        guard = DeliveryGuard()
        self.assertTrue(guard.permits_delivery())

        def close(*, permanent):
            self.assertFalse(guard.permits_delivery())

        def overlap(*, permanent):
            guard.interrupt('network', close)
            self.assertFalse(guard.permits_delivery())

        guard.interrupt('sleep', close)
        self.assertFalse(guard.permits_delivery())
        guard.interrupt('wake', overlap)
        self.assertTrue(guard.permits_delivery())

        def failed(*, permanent):
            raise OSError()

        with self.assertRaises(OSError):
            guard.interrupt('vault-lock', failed)
        self.assertFalse(guard.permits_delivery())
        guard.interrupt('network', close)
        self.assertTrue(guard.permits_delivery())


class TransitionTests(unittest.TestCase):
    # Reuse the isolated desktop host, synthetic session row and offline guard.
    setUp = wake.DesktopDeliveryTests.setUp
    post = wake.DesktopDeliveryTests.post

    def transition(self, listener, method, operation, check):
        """Pause just after a real render or issue while its caller still owns its lock."""
        preview = self.app.vpn_preview
        entered, closing, release = threading.Event(), threading.Event(), threading.Event()
        original, close = getattr(listener, method), preview.close

        def pause(*args, **kwargs):
            result = original(*args, **kwargs)
            entered.set()
            if not release.wait(8):
                raise AssertionError('test barrier timed out')
            return result

        def wait_for_lock(*, permanent):
            closing.set()
            close(permanent=permanent)

        with patch.object(listener, method, pause), patch.object(preview, 'close', wait_for_lock), \
                ThreadPoolExecutor(max_workers=2) as workers:
            pending = workers.submit(operation)
            try:
                self.assertTrue(entered.wait(3))
                signal = workers.submit(self.observer.on_network, current=('192.0.2.1',))
                self.assertTrue(closing.wait(3))
                self.assertFalse(signal.done())
                check()
            finally:
                release.set()
            signal.result(timeout=3)
            return pending.result(timeout=3)

    def test_second_window_cannot_use_old_link_while_reissue_delays_close(self):
        old = self.post(self.issue)['url']
        self.assertEqual(self.reader.get(old).status_code, 200)
        other = self.enterContext(httpx.Client(base_url=self.client.base_url, timeout=3, trust_env=False,
                                              headers={'X-Workbench-Token': self.app.token}))
        self.assertEqual(other.post(wake.URL, json=dict(action='status')).status_code, 200)
        subs = self.app.vpn_preview.subscriptions

        def check():
            with patch.object(subs, '_profile', wraps=subs._profile) as render:
                denied = self.reader.get(old)
                self.assertEqual(denied.status_code, 404)
                self.assertFalse(denied.content)
                self.assertFalse(render.called)
            busy = other.post(wake.URL, json=self.issue)
            self.assertEqual(busy.status_code, 409)
            self.assertEqual(busy.json()['code'], 'busy')

        response = self.transition(subs, 'issue', lambda: self.client.post(wake.URL, json=self.issue), check)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()['code'], 'preview_expired')
        self.assertFalse('pwg_' in response.text)
        state = self.post(dict(action='status'))
        self.assertFalse(state['devices']['listening'])
        self.assertEqual(state['devices']['served'], [])
        fresh = dict(self.issue, delivery_revision=state['delivery']['revision'])
        replacement = self.post(fresh)['url']
        stale = other.post(wake.URL, json=self.issue)
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(stale.json()['code'], 'preview_expired')
        self.assertEqual(self.reader.get(replacement).status_code, 200)

    def test_interrupt_during_render_discards_profile_without_recording_a_send(self):
        # Ensure a replacement listener, not only the initial one, enforces the guard.
        self.observer.on_network(current=('192.0.2.2',))
        revision = self.post(dict(action='status'))['delivery']['revision']
        first = self.post(dict(self.issue, delivery_revision=revision))
        subs = self.app.vpn_preview.subscriptions
        with patch.object(subs._store, 'record_delivery', wraps=subs._store.record_delivery) as record:
            response = self.transition(subs, '_render', lambda: self.reader.get(first['url']), lambda: None)
            self.assertEqual(response.status_code, 404)
            self.assertFalse(response.content)
            self.assertFalse(record.called)
