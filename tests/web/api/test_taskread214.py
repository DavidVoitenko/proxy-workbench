"""Private job long polling over the loopback API and the watch-jobs CLI."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from functools import partial
import json
import socket
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.own.search import matches as private_matches
from tests.proxies.jobs import test_readwatch213 as fixture


class WaitingSearch(unittest.TestCase):
    complete = fixture.PrivateWatch.complete
    cli = fixture.PrivateWatch.cli

    def setUp(self):
        # Two server slots allow just one concurrent long poll, on either route.
        with patch.object(apiv1, 'make_server', partial(apiv1.make_server, max_concurrency=2)):
            fixture.PrivateWatch.setUp(self)
        self.path = '/v1/jobs/' + self.job
        self.query = '?progress=true&matches=true'
        self.client = self.enterContext(httpx.Client(
            base_url=f'http://127.0.0.1:{self.server.server_port}', trust_env=False,
            headers={'Authorization': 'Bearer ' + fixture.OWNER}, timeout=4))

    def read(self, tag='', wait='15'):
        headers = {'If-None-Match': tag} if tag else {}
        return self.client.get(self.path + self.query + '&wait_s=' + wait, headers=headers)

    def test_only_active_conditional_reads_wait_and_timeout_preserves_the_tag(self):
        first = self.read()
        tag = first.headers['etag']
        for bad in ('-1', '16', 'nan', 'inf', '1&wait_s=1', '1&eta=true'):
            self.assertEqual(self.read(tag, bad).status_code, 400)
        for missing in ('', 'progress=true&', 'matches=true&'):
            self.assertEqual(self.client.get(self.path + '?' + missing + 'wait_s=1').status_code, 400)
        with patch.object(private_matches, '_member_query', side_effect=AssertionError('rescanned')):
            started = time.monotonic()
            response = self.read(tag, '.06')
            self.assertGreaterEqual(time.monotonic() - started, .05)
        self.assertEqual((response.status_code, response.content, response.headers['etag']), (304, b'', tag))
        self.store.finish(self.job)
        with patch.object(self.server, 'wait_cancelled', side_effect=AssertionError('unexpected wait')):
            terminal = self.read(tag)
            self.assertEqual(terminal.json()['state'], 'partial')
            self.assertEqual(self.read(terminal.headers['etag']).status_code, 304)
            self.assertEqual(self.read('W/"unknown"').status_code, 200)
        self.assertEqual(json.loads(apiv1.openapi_path().read_text()), apiv1.openapi_document())

    def test_expiry_without_commit_bounds_the_first_wait(self):
        self.complete(fixture.FIRST, lifetime=.125)
        initial = self.client.get(self.path + self.query)
        self.assertEqual(initial.json()['matches']['found'], 1)
        intervals = []
        pause = self.server.wait_cancelled

        def expire(connection, seconds):
            intervals.append(seconds)
            cancelled = pause(connection, seconds)
            self.now += .125
            return cancelled

        with patch.object(self.server, 'wait_cancelled', expire):
            answer = self.read(initial.headers['etag'], '.8')
        self.assertLessEqual(intervals[0], .125)
        self.assertEqual(answer.json()['matches']['items'], [])
        self.assertNotIn(fixture.FIRST, answer.text)

    def test_commit_during_wait_releases_sqlite_and_delivers_the_final_selection(self):
        initial = self.read()
        batch = '/v1/jobs/progress?ids=' + self.job + '&wait_s=.01'
        header = {'If-None-Match': self.client.get(batch).headers['etag']}
        waiting, committed = threading.Event(), threading.Event()

        def observe(connection, seconds):
            waiting.set()
            return not committed.wait(2)

        with patch.object(self.server, 'wait_cancelled', observe), ThreadPoolExecutor(1) as pool:
            future = pool.submit(self.read, initial.headers['etag'])
            try:
                self.assertTrue(waiting.wait(2))
                refusal = self.client.get(batch, headers=header)
                self.assertEqual(refusal.status_code, 429)
                self.assertEqual(refusal.json()['error']['code'], 'E_LIMIT_CONCURRENCY')
                self.conn.execute('PRAGMA busy_timeout=100')
                self.assertEqual(self.conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0], 0)
                self.complete(fixture.FIRST)
                self.store.finish(self.job, state='cancelled')
            finally:
                committed.set()
            response = future.result(timeout=3)
        header = {'If-None-Match': self.client.get(batch).headers['etag']}
        self.assertEqual(self.client.get(batch, headers=header).status_code, 304)
        final = response.json()
        self.assertEqual(final['state'], 'cancelled')
        self.assertEqual(final['matches']['items'][0]['proxy'], fixture.FIRST)
        self.assertEqual(final['progress']['finished'], 1)

    def test_permission_lost_while_reading_new_matches_discards_the_response(self):
        tag = self.read().headers['etag']
        self.complete(fixture.FIRST)
        old = self.keys.principals[fixture.OWNER]
        select = private_matches._member_query

        def revoke(*args):
            self.keys.principals[fixture.OWNER] = replace(
                old, permissions=old.permissions - {'read.results.detail'})
            return select(*args)

        with patch.object(private_matches, '_member_query', revoke):
            denied = self.read(tag)
        self.assertEqual(denied.status_code, 403)
        self.assertNotIn(fixture.FIRST, denied.text + repr(self.keys.audit_log))

    def test_disconnect_interrupts_wait(self):
        tag = self.read().headers['etag']
        started, stopped = threading.Event(), threading.Event()
        pause = self.server.wait_cancelled

        def observe(connection, seconds):
            started.set()
            if pause(connection, seconds):
                stopped.set()
                return True
            return False

        with patch.object(self.server, 'wait_cancelled', observe):
            with socket.create_connection(('127.0.0.1', self.server.server_port), timeout=2) as client:
                client.sendall((f'GET {self.path}{self.query}&wait_s=15 HTTP/1.1\r\nHost: 127.0.0.1\r\n'
                                f'Authorization: Bearer {fixture.OWNER}\r\nIf-None-Match: {tag}\r\n\r\n').encode())
                self.assertTrue(started.wait(2))
            self.assertTrue(stopped.wait(2))

    def test_cli_idle_window_and_access_loss_without_a_database_commit(self):
        pause = self.server.wait_cancelled

        def drop_access(connection, seconds):
            if len(self.polls) == 2:
                self.keys.principals.pop(fixture.OWNER, None)
            return pause(connection, seconds)

        with patch.object(self.server, 'wait_cancelled', drop_access):
            rows = self.cli('--matches', expected=2)
        self.assertEqual([status for status, _, _ in self.polls], [200, 304, 401])
        self.assertEqual([row['type'] for row in rows], ['matches', 'progress'])
