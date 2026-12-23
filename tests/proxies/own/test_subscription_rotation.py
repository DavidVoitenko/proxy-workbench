"""HTTP delivery races on temporary, synthetic device grants and an encrypted file."""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing
import http.client
import json
import os
from pathlib import Path
from queue import Queue
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import desk as personal, history as personal_history
from proxy_workbench.vpn.sharing import grants as vpn_grants, server as vpn_subscription
from tests.support.offline_guard import offline_network


PHRASE = 'fixture-only-passphrase'
PRIVATE = 'fixture-only-password'


def fetch(answer):
    url = urlsplit(answer['url'])
    if url.hostname != '127.0.0.1':
        raise AssertionError('not a loopback fixture')
    with closing(http.client.HTTPConnection(url.hostname, url.port, timeout=6)) as conn:
        conn.request('GET', url.path)
        response = conn.getresponse()
        return response.status, response.read()


@unittest.skipUnless(file_vault.supported(), 'encrypted file unavailable on this build')
@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class SubscriptionRotationTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = self.enterContext(closing(personal.PersonalDesk(self.home, system_vault_factory=lambda: None)))
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))
        plan = self.desk.handle('preview', dict(text=f'https://demo:{PRIVATE}@fixture.invalid:8080'))
        row, = self.desk.handle('import', dict(ticket=plan['ticket'], storage='file', provider='Demo'))['items']
        self.now = time.time()
        conn = self.desk._db['file']
        self.assertTrue(personal_history.record(conn, row['id'], row['revision'], 'https://test.invalid/',
                                                'passed', 10, self.now, country='DE'))
        conn.execute("UPDATE personal SET checked_at=?, status='passed' WHERE id=?", (self.now, row['id']))
        self.desk._save_file()
        self.selection = [{key: row[key] for key in ('id', 'revision', 'storage')}]
        self.subs = self.enterContext(closing(vpn_subscription.Subscriptions(self.desk, clock=lambda: self.now)))
        self.store = vpn_grants.GrantStore(self.home, clock=lambda: self.now)

    def issue(self):
        return self.subs.issue(self.selection, kind='links', ttl=60, confirm=True,
                               include_credentials=True, confirm_credentials=True)

    def during_render(self, change):
        answer = self.issue()
        ready, resume = threading.Event(), threading.Event()
        render = self.subs._render

        def pause(*args):
            profile = render(*args)
            ready.set()
            if not resume.wait(5):
                raise AssertionError('test did not release render')
            return profile

        with patch.object(self.subs, '_render', pause), ThreadPoolExecutor(max_workers=2) as pool:
            request = pool.submit(fetch, answer)
            try:
                self.assertTrue(ready.wait(3))
                pool.submit(change, answer['grant']['id']).result(timeout=3)
            finally:
                resume.set()
            code, body = request.result(timeout=5)
        self.assertEqual(code, 404)
        self.assertFalse(body)
        self.assertEqual(self.subs.status()['served'], [])
        self.assertEqual(self.store.status()['active'], 0)
        self.assertEqual(fetch(answer), (404, b''))
        self.assertEqual(self.store.status()['grants'][0]['uses'], 1)

    def test_password_rotates_after_resolution(self):
        self.during_render(lambda _: self.desk.handle('rotate', dict(
            ids=[self.selection[0]['id']], password='new-fixture-password')))

    def test_reopening_same_vault_during_render_invalidates_original_identity(self):
        def reopen(_):
            self.desk.handle('vault-lock', {})
            self.desk.handle('vault-unlock', dict(password=PHRASE))

        self.during_render(reopen)
        self.assertEqual(fetch(self.issue())[0], 200)

    def test_expiry_during_render(self):
        self.during_render(lambda _: setattr(self, 'now', self.now + 60))

    def test_other_store_revokes_during_render(self):
        self.during_render(self.store.revoke)

    def test_only_a_complete_profile_write_reports_delivery(self):
        answer = self.issue()
        handler = self.subs._server.RequestHandlerClass
        end_headers = handler.end_headers
        handle = self.subs._request
        results = Queue()

        def observe(request):
            results.put(handle(request))

        def short_body(request):
            end_headers(request)
            write = request.wfile.write
            request.wfile.write = lambda data: write(data[:1])

        with patch.object(self.subs, '_request', observe):
            with patch.object(handler, 'end_headers', short_body):
                with self.assertRaises(http.client.IncompleteRead):
                    fetch(answer)
                self.assertIs(results.get(timeout=3), False)
                self.assertEqual(self.store.activity(deliveries=True)['grants'][0]['sent'], 0)
            self.assertEqual(fetch(answer)[0], 200)
            self.assertIs(results.get(timeout=3), True)
            self.assertEqual(self.store.activity(deliveries=True)['grants'][0]['sent'], 1)
            self.subs.revoke(answer['grant']['id'])
            self.assertEqual(fetch(answer), (404, b''))
            self.assertIs(results.get(timeout=3), False)

    def test_status_omits_external_revocations_and_expirations_before_a_get(self):
        one, two = self.issue(), self.issue()
        self.store.revoke(one['grant']['id'])
        active = self.subs.status()['served']
        self.assertEqual([item['grant']['id'] for item in active], [two['grant']['id']])
        self.now += 60
        self.assertEqual(self.subs.status()['served'], [])

    def test_second_close_waits_for_the_listener_to_stop(self):
        self.issue()
        server, thread = self.subs._server, self.subs._thread
        shutdown = server.shutdown
        stopping, release, joining = threading.Event(), threading.Event(), threading.Event()

        def delayed_shutdown():
            stopping.set()
            release.wait(5)
            shutdown()

        def close_again():
            joining.set()
            self.subs.close()

        with patch.object(server, 'shutdown', delayed_shutdown), ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(self.subs.close)
            try:
                self.assertTrue(stopping.wait(3))
                second = pool.submit(close_again)
                self.assertTrue(joining.wait(3))
                self.assertFalse(wait([second], timeout=0.15).done)
            finally:
                release.set()
            first.result(timeout=3)
            second.result(timeout=3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(server.fileno(), -1)
        self.assertFalse(self.subs.status()['listening'])

    def test_two_revocations_wait_for_committed_response_without_holding_desk(self):
        first, second = self.issue(), self.issue()
        handler = self.subs._server.RequestHandlerClass
        end_headers = handler.end_headers
        committed, release = threading.Event(), threading.Event()
        started = threading.Barrier(3, timeout=3)

        def pause_write(request):
            end_headers(request)
            committed.set()
            release.wait(5)

        def revoke(answer):
            started.wait()
            return self.subs.revoke(answer['grant']['id'])

        with patch.object(handler, 'end_headers', pause_write), ThreadPoolExecutor(max_workers=4) as pool:
            request = pool.submit(fetch, first)
            try:
                self.assertTrue(committed.wait(3))
                revokes = [pool.submit(revoke, item) for item in (first, second)]
                started.wait()
                pool.submit(self.desk.handle, 'vault-lock', {}).result(timeout=3)
                done, _ = wait(revokes, timeout=0.15, return_when=FIRST_COMPLETED)
                self.assertFalse(done)
            finally:
                release.set()
            code, body = request.result(timeout=4)
            self.assertEqual(code, 200)
            self.assertIn(PRIVATE.encode(), body)
            for task in revokes:
                self.assertEqual(task.result(timeout=3)['state'], 'revoked')
        self.assertEqual(self.subs.status()['served'], [])
        self.assertEqual(self.store.status()['active'], 0)
        for answer in (first, second):
            self.assertEqual(fetch(answer), (404, b''))
            self.assertNotIn(answer['url'], json.dumps(self.subs.status()))
        thread = self.subs._thread
        self.subs.close()
        self.assertFalse(thread.is_alive())
        self.assertFalse(self.subs.status()['listening'])
