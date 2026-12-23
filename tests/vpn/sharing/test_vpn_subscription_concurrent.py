"""Owner shutdown while one loopback read is in the vault and another queues."""
from concurrent.futures import ThreadPoolExecutor
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import grants as vpn_grants
from tests.vpn import test_subscription_renew as renew
from tests.proxies.own.test_subscription_rotation import fetch


class ConcurrentSubscriptionTests(unittest.TestCase):
    setUp = renew.SubscriptionRenewTests.setUp
    instance = renew.SubscriptionRenewTests.instance
    add_accesses = renew.SubscriptionRenewTests.add_accesses
    record = renew.SubscriptionRenewTests.record
    issue = renew.SubscriptionRenewTests.issue

    def test_close_does_not_wait_for_pending_credential_prompt_or_queued_reader(self):
        first, second = self.issue(credentials=True), self.issue(credentials=True)
        prompted, queued, resume = threading.Event(), threading.Event(), threading.Event()
        handler = self.subs._server.RequestHandlerClass
        read, resolve = handler.do_GET, self.subs._pool.resolve

        def observe(request):
            if prompted.is_set():
                queued.set()
            return read(request)

        def delayed_resolve():
            prompted.set()
            if not resume.wait(6):
                raise AssertionError('credential prompt was not released')
            return resolve()

        with patch.object(handler, 'do_GET', observe), \
                patch.object(self.subs._pool, 'resolve', side_effect=delayed_resolve) as prompts, \
                ThreadPoolExecutor(max_workers=4) as workers:
            pending = workers.submit(fetch, first)
            try:
                self.assertTrue(prompted.wait(2))
                waiting = workers.submit(fetch, second)
                self.assertTrue(queued.wait(2))
                revoke = workers.submit(self.subs.revoke, second['grant']['id'])
                stop = workers.submit(self.subs.close)
                self.assertEqual(revoke.result(timeout=2)['state'], 'revoked')
                stop.result(timeout=2)
                self.assertFalse(self.subs.status()['listening'])
                store = vpn_grants.GrantStore(self.home, clock=lambda: self.now)
                self.assertEqual(store.status()['active'], 0)
            finally:
                resume.set()
            for request in (pending, waiting):
                status, body = request.result(timeout=3)
                self.assertEqual(status, 404)
                self.assertFalse(body)
            prompts.assert_called_once()
        rows = store.activity(deliveries=True)['grants']
        self.assertEqual(sorted((r['state'], r['uses'], r['sent']) for r in rows),
                         [('revoked', 0, 0), ('revoked', 1, 0)])
