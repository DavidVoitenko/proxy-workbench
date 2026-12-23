"""Private saved HTTPS summaries through the loopback /v1 HTTP server."""
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import replace
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.proxies.own.search import api as private_find_api
from proxy_workbench.proxies.health import digest
from tests.web.api import test_outage323 as check
from tests.proxies.health import test_private_pause163 as search


class JobDigest(unittest.TestCase):
    client = check.Recovery.client
    segment = check.Recovery.segment
    start = check.Recovery.start
    send = search.SearchInterruption.send
    find = search.SearchInterruption.start

    def setUp(self):
        search.SearchInterruption.setUp(self)
        self.service = self.api.service
        self.reader = apiv1.Principal('reader', collections=(self.group,), pools=('allowed',),
                                     permissions=frozenset(('jobs.read', 'read.results', 'read.results.detail')))
        self.grants = self.api.keys.principals
        self.grants['reader'] = self.reader
        server = apiv1.ApiV1(self.service, self.api.keys, apiv1.ApiConfig(port=0)).make_server()
        thread = threading.Thread(target=server.serve_forever, args=(.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.http = self.enterContext(httpx.Client(base_url=f'http://127.0.0.1:{server.server_port}/v1/jobs/',
                                                  trust_env=False, timeout=10))

    def get(self, path, status=200, tag='', key='reader'):
        headers = {'Authorization': 'Bearer ' + key}
        if tag:
            headers['If-None-Match'] = tag
        response = self.http.get(path, headers=headers)
        self.assertEqual(response.status_code, status, response.text[:300])
        if status == 304:
            self.assertEqual((response.headers['etag'], response.content), (tag, b''))
        if status >= 400:
            self.assertNotIn('etag', response.headers)
        for marker in ('192.0.2.', '.invalid', 'fixture', 'resume_seq', 'summary"', 'recommendation',
                       self.group, 'input_digest', 'idempotency_key', '://'):
            self.assertNotIn(marker, response.text)
        return response

    def complete(self):
        key = self.start(protect=False)
        self.segment(lambda i, s: 200, 'succeeded')
        return key

    def test_scoped_history_and_mixed_snapshot(self):
        earlier = self.complete()
        latest = self.complete()
        path = latest + '?digest=true'
        before = list(self.conn.iterdump())
        self.calls.clear()
        report = self.get(path)
        self.assertIn('no-store', report.headers['cache-control'])
        self.assertEqual(set(report.json()), {'digest', 'id'})
        self.assertEqual(report.json()['digest']['history']['jobs'], 2)
        self.assertEqual(report.json()['digest']['services'][0]['history']['finding'], 'passed')
        tag = report.headers['etag']
        self.get(path, 304, tag)
        page = f'progress?ids={latest},missing,{earlier}&digest=true'
        with patch.object(digest, 'measure', wraps=digest.measure) as measure:
            data = self.get(page).json()
            self.assertEqual(measure.call_count, 2)
        self.assertEqual([row['id'] for row in data['items']], [latest, 'missing', earlier])
        self.assertEqual(data['items'][0]['digest'], report.json()['digest'])
        self.assertEqual(data['totals'], dict(total=12, finished=12, unfinished=0))
        self.assertEqual(self.calls, [])
        self.assertEqual(before, list(self.conn.iterdump()))
        # Filter before deserializing the foreign queue or its checkpoints.
        self.hide(earlier)
        with patch.object(digest, '_private', wraps=digest._private) as read:
            self.get(earlier + '?digest=true', 404)
            without = self.get(path, tag=tag).json()['digest']
            self.assertEqual(without['history']['jobs'], 1)
            data = self.get(page).json()
            self.assertEqual([r.args[1] for r in read.call_args_list], [latest, latest])
        self.assertEqual((data['visible'], data['totals']['total']), (1, 6))
        for row in data['items'][1:]:
            self.assertEqual(row, dict(id=row['id'], status=404, code='E_STATE_NOT_FOUND'))
        self.grants['reader'] = replace(self.reader, collections=('elsewhere',))
        with patch.object(digest, '_private', side_effect=AssertionError):
            self.get(path, 404, tag)
            self.assertEqual(self.get(page).json()['visible'], 0)

    def hide(self, job):
        self.conn.execute("UPDATE job SET scope_json=json_set(scope_json,'$.filters.pool_id','hidden') WHERE id=?",
                          (job,))
        self.conn.commit()

    def test_pinned_reuse_requires_visible_original_job(self):
        first = self.find(want=1)
        self.segment(lambda i, s: 200, 'partial')
        second = self.find(want=1)
        self.segment(lambda i, s: 200, 'partial')
        path = second + '?digest=true'
        reply = self.get(path)
        self.assertEqual(reply.json()['digest']['search']['reused'], 1)
        self.hide(first)
        with patch.object(digest._Observations, 'reused', side_effect=AssertionError):
            self.get(path, 404, reply.headers['etag'])

    def test_time_only_changes_and_expiry_during_read(self):
        key = self.complete()
        path = f'progress?ids={key}&digest=true'
        reply = self.get(path)
        self.assertEqual(reply.json()['items'][0]['digest']['queue']['confirmed'], 6)
        until, = self.conn.execute('SELECT max(valid_until) FROM results').fetchone()
        measure = digest.measure

        def delayed(*args):
            result = measure(*args)
            self.service.clock = lambda: until
            return result

        with patch.object(digest, 'measure', delayed):
            updated = self.get(path, tag=reply.headers['etag'])
        queue = updated.json()['items'][0]['digest']['queue']
        self.assertEqual((queue['confirmed'], queue['fresh']), (0, 0))
        self.get(path, 304, updated.headers['etag'])
        self.service.clock = time.time
        self.get(path, tag=updated.headers['etag'])
        self.conn.execute('DELETE FROM membership WHERE collection_id=?', (self.group,))
        self.conn.commit()
        self.assertEqual(self.get(path, tag=reply.headers['etag']).json()['visible'], 0)

    def test_paused_queue_does_not_inherit_other_delays(self):
        key = self.start()
        self.segment(lambda i, s: httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        path = key + '?digest=true'
        other = self.store.submit('check', jobs.Scope('elsewhere', 'fixture', 1))
        self.store.save_checkpoint(other.id, 'execution', dict(next_attempt_at=time.time() + 180))
        reply = self.get(path)
        report = reply.json()['digest']
        self.assertEqual((report['finding'], report['http_status'], report['queue']['pending']),
                         ('service_pause', 503, 6))
        self.assertLessEqual(report['wait_until'], time.time() + 60)
        self.service.clock = lambda: report['wait_until']
        self.assertNotIn('wait_until', self.get(path, tag=reply.headers['etag']).json()['digest'])

    def test_closed_query_and_grants(self):
        key = self.complete()
        path = key + '?digest=true'
        tag = self.get(path).headers['etag']
        with patch.object(digest, '_private', side_effect=AssertionError):
            for permission in self.reader.permissions:
                self.grants['reader'] = replace(self.reader, permissions=self.reader.permissions - {permission})
                self.get(path, 403, tag)
            self.grants['reader'] = replace(self.reader, kind='subscription')
            self.get(path, 403, tag)
            self.grants['reader'] = self.reader
            for extra in ('digest=false', 'matches=true', 'progress=true', 'recovery=true', 'wait_s=1',
                          'eta=true', 'url=x'):
                self.get(path + '&' + extra, 400)
            for ids in ('', 'a,a', 'a&ids=b', ','.join(str(i) for i in range(21)), 'abc&wait_s=1'):
                self.get('progress?digest=true&ids=' + ids, 400)
        self.grants['other'] = replace(self.reader, key_id='other')
        self.assertNotEqual(self.get(path, key='other', tag=tag).headers['etag'], tag)

    def test_denylist_and_changed_profile_invalidate_conditional_reads(self):
        path = self.complete() + '?digest=true'
        reply = self.get(path)
        rules = self.home / 'denylist.txt'
        rules.write_text('192.0.2.1\n')
        self.get(path, 404, reply.headers['etag'])
        rules.write_text('')
        self.get(path, 304, reply.headers['etag'])
        self.conn.execute("UPDATE profiles SET archived_at=1 WHERE id='fixture'")
        self.conn.commit()
        self.get(path, 404, reply.headers['etag'])

    def test_pool_revoked_during_history_scan(self):
        earlier = self.complete()
        path = self.complete() + '?digest=true'
        before = self.get(path)
        began, release = threading.Event(), threading.Event()
        measure = digest.measure

        def delayed(*args):
            if args[1]['job_id'] == earlier:
                began.set()
                self.assertTrue(release.wait(5))
            return measure(*args)

        with patch.object(digest, 'measure', delayed), ThreadPoolExecutor(1) as pool:
            try:
                reply = pool.submit(self.get, path, tag=before.headers['etag'])
                self.assertTrue(began.wait(5))
                self.hide(earlier)
            finally:
                release.set()
            self.assertEqual(reply.result(5).json()['digest']['history']['jobs'], 1)

    def test_concurrent_conditional_reads_recheck_credentials(self):
        path = self.complete() + '?digest=true'
        tag = self.get(path).headers['etag']
        measure = digest.measure
        for expected, principal in ((304, self.reader), (403, replace(self.reader, pools=('elsewhere',))),
                                    (401, replace(self.reader, expires_at=time.time() - 1)), (401, None)):
            began, joined, release = threading.Event(), threading.Event(), threading.Event()
            self.grants['reader'] = self.reader

            class Joined(Future):
                def result(self, timeout=None):
                    joined.set()
                    return super().result(timeout=timeout)

            def delayed(*args):
                began.set()
                self.assertTrue(release.wait(5))
                return measure(*args)

            with (patch.object(private_find_api, 'Future', Joined),
                  patch.object(digest, 'measure', side_effect=delayed) as scan, ThreadPoolExecutor(2) as pool):
                try:
                    first = pool.submit(self.get, path, expected, tag)
                    self.assertTrue(began.wait(5))
                    second = pool.submit(self.get, path, expected, tag)
                    self.assertTrue(joined.wait(5))
                    self.grants['reader'] = principal
                finally:
                    release.set()
                for task in first, second:
                    task.result(5)
                self.assertEqual(scan.call_count, 1)
            self.assertFalse(self.service._pending_matches)
