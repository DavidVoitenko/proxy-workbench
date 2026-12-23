"""Profile prepared, HTTP response not yet committed. Synthetic loopback only."""
from concurrent.futures import ThreadPoolExecutor
import json
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import grants as vpn_grants
from proxy_workbench.network.trusted_networks import NetworkTracker, TrustPolicy
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.vpn.wake import DeliveryGuard
from tests.vpn import test_subscription_renew as renew
from tests.proxies.own.test_subscription_rotation import fetch
from tests.vpn.sharing.test_vpn_subscription import HOST, SECRETS


class SubscriptionLifecycleTests(unittest.TestCase):
    setUp = renew.SubscriptionRenewTests.setUp
    instance = renew.SubscriptionRenewTests.instance
    add_accesses = renew.SubscriptionRenewTests.add_accesses
    record = renew.SubscriptionRenewTests.record
    issue = renew.SubscriptionRenewTests.issue

    def before_delivery(self, change):
        answer = self.issue(credentials=True)
        ready, resume = threading.Event(), threading.Event()
        prepare = self.subs._profile

        def pause(*args):
            result = prepare(*args)
            ready.set()
            if not resume.wait(6):
                raise AssertionError('profile handoff timed out')
            return result

        with patch.object(self.subs, '_profile', pause), ThreadPoolExecutor(max_workers=2) as workers:
            request = workers.submit(fetch, answer)
            try:
                self.assertTrue(ready.wait(3))
                workers.submit(change, answer['grant']['id']).result(timeout=3)
            finally:
                resume.set()
            status, body = request.result(timeout=3)
        self.assertEqual(status, 404)
        self.assertFalse(body)
        status = self.subs.status()
        self.assertFalse(status['served'])
        if status['listening']:
            self.assertEqual(fetch(answer), (404, b''))
        store = vpn_grants.GrantStore(self.home, clock=lambda: self.now)
        row, = store.activity(deliveries=True)['grants']
        self.assertEqual((row['state'], row['uses'], row['sent']), ('revoked', 1, 0))
        public = json.dumps([status, store.journal()])
        for marker in (*SECRETS, HOST, 'pwg_'):
            self.assertNotIn(marker, public)

    def test_expiry_at_handoff(self):
        self.before_delivery(lambda _: setattr(self, 'now', self.now + 60))

    def test_selected_access_removed_at_handoff(self):
        self.before_delivery(lambda _: self.desk.handle('delete', dict(ids=[self.rows[0]['id']])))

    def test_external_revoke_at_handoff(self):
        self.before_delivery(vpn_grants.GrantStore(self.home, clock=lambda: self.now).revoke)

    def test_owner_revoke_during_preparation(self):
        self.before_delivery(self.subs.revoke)

    def test_exit_during_preparation(self):
        self.before_delivery(lambda _: self.subs.close())
        self.assertFalse(self.subs.status()['listening'])

    def test_tracker_clock_failure_on_wake_still_closes_and_allows_retry(self):
        guard = DeliveryGuard()
        wall = self.now
        guard.attach_tracker(NetworkTracker(TrustPolicy.new(), wall=lambda: wall))

        def wake(_):
            nonlocal wall
            wall = float('nan')
            with self.assertRaisesRegex(VpnError, 'clock_unavailable'):
                guard.interrupt('wake', lambda **kwargs: self.subs.close())

        with patch.object(self.subs, '_permits_delivery', guard.permits_delivery):
            self.before_delivery(wake)
        self.assertFalse(self.subs.status()['listening'])
        self.assertFalse(guard.permits_delivery())
        wall = self.now
        guard.interrupt('wake', lambda **kwargs: self.subs.close())
        self.assertTrue(guard.permits_delivery())
