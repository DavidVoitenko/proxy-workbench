"""Private interruption paths on loopback with saved synthetic HTTPS checkpoints."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from io import StringIO
import json
import os
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import v1 as apiv1
from proxy_workbench.proxies.jobs import store as jobs, watch as watch_jobs
from proxy_workbench.proxies.health import digest as target_health_digest, pause as target_health_pause
from tests.proxies.health import test_api_digest170 as api
from tests.proxies.checks import test_stored_pause161 as stored
from tests.proxies.jobs import test_watch_jobs_digest171 as watch
from tests.support.workbench_support import add_candidates


class PathPages(unittest.TestCase):
    # Disposable workspace with offline_network, scoped keys, a real HTTP
    # listener and MockTransport for the worker creating the initial history.
    setUp = watch.WatchDigest.setUp
    cli = watch.WatchDigest.cli
    client = api.JobDigest.client
    start = api.JobDigest.start
    complete = api.JobDigest.complete
    segment = api.JobDigest.segment
    send = api.JobDigest.send
    find = api.JobDigest.find
    hide = api.JobDigest.hide
    get = api.JobDigest.get

    def resume(self, answer, expected='paused'):
        time.sleep(.025)
        self.store.resume(self.job)
        return self.segment(answer, expected)

    def test_api_and_cli_follow_the_same_item_per_service_without_work(self):
        key = self.start()
        self.segment(lambda i, s: 502 if s == 1 else 504, 'paused')
        self.resume(lambda i, s: 200 if s == 1 else 503)
        self.resume(lambda i, s: 503 if s == 1 else 200)
        time.sleep(.025)
        before = list(self.conn.iterdump())
        self.calls.clear()
        path = key + '?digest=true&path_service=1&path_limit=2'
        first = self.get(path)
        self.assertIn('no-store', first.headers['cache-control'])
        self.assertEqual(set(first.json()), {'id', 'path_recovery'})
        page = first.json()['path_recovery']
        self.assertEqual(page['counts'], dict(still_failing=3, recovered=0, unconfirmed=0))
        self.assertEqual(page['items'][0], dict(service=1, item=1, outcome='still_failing',
                                                first_run=1, first_failure='http_502',
                                                last_pass_run=2, last_run=3, last_result='http_503'))
        self.assertEqual((page['total'], page['offset'], len(page['items'])), (3, 0, 2))
        tail = path + '&path_cursor=' + page['next_cursor']
        last = self.get(tail)
        self.assertNotEqual(first.headers['etag'], last.headers['etag'])
        for url, reply in ((path, first), (tail, last)):
            self.get(url, 304, reply.headers['etag'])
        end = last.json()['path_recovery']
        self.assertEqual((end['source'], end['offset'], end['items'][0]['item'], end['next_cursor']),
                         (page['source'], 2, 3, None))
        result = self.cli([key], '--snapshot-paths', '2', '--max-requests', '1')
        self.assertEqual((result['type'], result['job_id']), ('paths.snapshot', key))
        report = result['path_recovery']
        self.assertEqual((report['service'], report['runs'], report['counts']['recovered']), (2, 3, 3))
        self.assertEqual(report['items'][2]['last_pass_run'], 3)
        self.assertFalse(report.keys() & {'source', 'limit', 'offset', 'next_cursor'})
        with patch.object(target_health_pause, 'path_recovery', side_effect=AssertionError):
            for url in (key + '?digest=true', 'progress?digest=true&ids=' + key):
                self.assertNotIn('path_recovery', self.get(url).text)
        self.assertEqual(self.calls, [])
        self.assertEqual(before, list(self.conn.iterdump()))

    def test_missing_legacy_prefix_and_corrupt_positions(self):
        key = self.start()
        saved = self.segment(lambda i, s: 503, 'paused')
        del saved['interruption']['paths']
        self.store.save_checkpoint(key, 'execution', saved, emit=False)
        self.resume(lambda i, s: 502)
        latest = self.resume(lambda i, s: 200, 'succeeded')
        report = self.cli([key], '--snapshot-paths', '1')['path_recovery']
        self.assertEqual((report['unavailable_runs'], report['items'][0]['first_run']), ([1], 2))
        latest['interruption']['paths'][0] = ['CCC', 'CCC']
        self.store.save_checkpoint(key, 'execution', latest, emit=False)
        report = self.cli([key], '--snapshot-paths', '1')['path_recovery']
        self.assertEqual((report['total'], report['items'], report['unavailable_runs']), (0, [], [1, 2, 3]))

    def test_stored_queue_respects_smaller_page_cap_and_rechecks_the_seal(self):
        key = stored.StoredInterruption.start(self)
        self.segment(lambda i, s: 503, 'paused')
        time.sleep(.025)
        api_server = apiv1.ApiV1(self.service, self.api.keys, apiv1.ApiConfig(max_limit=1))
        path = '/v1/jobs/' + key
        query = 'digest=true&path_service=1'

        def page(extra=''):
            return api_server.handle(apiv1.Request('GET', path, query=query + extra, headers={
                'Host': '127.0.0.1', 'Authorization': 'Bearer reader'}))

        self.assertEqual(page('&path_limit=2').status_code, 400)
        first = page().json()['path_recovery']
        self.assertEqual((first['limit'], len(first['items']), first['total']), (1, 1, 3))
        sealed = self.store.checkpoint(key, 'collection')['state']
        self.store.save_checkpoint(key, 'collection', dict(sealed, queue_digest='0' * 64))
        self.assertEqual(page('&path_cursor=' + first['next_cursor']).status_code, 404)

    def test_reused_search_must_keep_its_visible_predecessor(self):
        prior = self.find(want=1)
        self.segment(lambda i, s: 200, 'partial')
        key = self.find()
        self.segment(lambda i, s: 200 if i == 1 else httpx.ConnectTimeout('private'), 'paused')
        self.resume(lambda i, s: 200, 'partial')
        path = key + '?digest=true&path_service=2&path_limit=1'
        first = self.get(path)
        page = first.json()['path_recovery']
        self.assertEqual((page['counts']['recovered'], page['counts']['unconfirmed']), (1, 2))
        self.assertEqual(page['items'][0]['item'], 3)
        self.hide(prior)
        self.get(path + '&path_cursor=' + page['next_cursor'], 404, first.headers['etag'])

    def test_rate_limit_and_time_change_without_an_event(self):
        key = self.start()
        self.segment(lambda i, s: 503, 'paused')
        self.resume(lambda i, s: httpx.Response(429, headers={'Retry-After': '60'}), 'partial')
        path = key + '?digest=true&path_service=1&path_limit=1'
        first = self.get(path)
        page = first.json()['path_recovery']
        self.assertEqual((page['last_run'], page['http_status'], page['stop_service']), ('RATE_LIMITED', 429, 1))
        self.assertEqual((page['items'][0]['last_result'], page['counts']['unconfirmed']), ('rate_limit', 3))
        self.service.clock = lambda: page['wait_until']
        self.get(path + '&path_cursor=' + page['next_cursor'], 409, first.headers['etag'])
        self.assertNotIn('wait_until', self.get(path, tag=first.headers['etag']).json()['path_recovery'])
        self.assertEqual(self.store.job(key).state, 'partial')

    def test_closed_query_grants_and_ineligible_jobs(self):
        other = self.complete()
        self.get(other + '?digest=true&path_service=1', 404)
        key = self.start()
        self.segment(lambda i, s: 503, 'paused')
        path = key + '?digest=true&path_service=1&path_limit=1'
        first = self.get(path)
        tag = first.headers['etag']
        cursor = first.json()['path_recovery']['next_cursor']
        tail = path + '&path_cursor=' + cursor
        self.get(key + '?digest=true&path_service=3', 404)
        self.get(tail.replace('path_service=1', 'path_service=2'), 409, tag)
        self.grants['another'] = replace(self.reader, key_id='another')
        self.get(tail, 409, tag, 'another')
        self.get(key + '?path_service=1', 400)
        self.get(key + '?digest=false&path_service=1', 400)
        self.get('progress?ids=' + key + '&digest=true&path_service=1', 400)
        with patch.object(target_health_digest, '_private', side_effect=AssertionError):
            for query in ('path_limit=1', 'path_cursor=' + cursor, 'path_service=21', 'path_service=0',
                          'path_service=1&path_limit=0', 'path_service=1&path_limit=101',
                          'path_service=1&path_service=2', 'path_service=1&path_cursor=',
                          'path_service=1&path_cursor=' + apiv1.encode_cursor('jobs', 4)):
                self.get(key + '?digest=true&' + query, 400)
            for extra in ('path_limit=1', 'eta=false', 'matches=true', 'wait_s=1', 'recovery=true', 'progress=true'):
                self.get(path + '&' + extra, 400)
            for permission in self.reader.permissions:
                self.grants['reader'] = replace(self.reader, permissions=self.reader.permissions - {permission})
                self.get(tail, 403, tag)
            self.grants['reader'] = replace(self.reader, kind='subscription')
            self.get(path, 403, tag)
            self.grants['reader'] = replace(self.reader, collections=('hidden',))
            self.get(path, 404, tag)
            self.grants['reader'] = self.reader
            self.hide(key)
            self.get(tail, 404, tag)

    def test_conditional_read_revalidates_credential_membership_and_policy(self):
        key = self.start()
        self.segment(lambda i, s: 503, 'paused')
        self.resume(lambda i, s: 200, 'succeeded')
        path = key + '?digest=true&path_service=1'
        tag = self.get(path).headers['etag']
        for status, change in ((401, lambda: self.grants.pop('reader')),
                               (403, lambda: self.grants.update(reader=replace(self.reader, pools=()))),
                               (404, lambda: (self.home / 'denylist.txt').write_text('192.0.2.1\n')),
                               (404, self.remove_member)):
            self.grants['reader'] = self.reader
            (self.home / 'denylist.txt').write_text('')
            started, release = threading.Event(), threading.Event()
            recover = target_health_pause.path_recovery

            def delayed(*args, **kwargs):
                report = recover(*args, **kwargs)
                started.set()
                self.assertTrue(release.wait(5))
                return report

            with patch.object(target_health_pause, 'path_recovery', delayed), ThreadPoolExecutor(1) as pool:
                try:
                    pending = pool.submit(self.get, path, status, tag)
                    self.assertTrue(started.wait(5))
                    change()
                finally:
                    release.set()
                pending.result(5)

    def remove_member(self):
        with self.conn:
            self.conn.execute('DELETE FROM membership WHERE endpoint_id=?', (self.keys[0],))

    def test_access_credentials_profile_and_resume_hide_the_queue(self):
        key = self.start()
        self.segment(lambda i, s: 200 if i == 0 else httpx.ConnectTimeout('private'), 'paused')
        time.sleep(.025)
        path = key + '?digest=true&path_service=1'
        tag = self.get(path).headers['etag']
        for sql, restore in (("UPDATE accesses SET mode='other'", "UPDATE accesses SET mode='none'"),
                             ("UPDATE profiles SET archived_at=1", "UPDATE profiles SET archived_at=NULL")):
            with self.conn:
                self.conn.execute(sql)
            self.get(path, 404, tag)
            with self.conn:
                self.conn.execute(restore)
            self.get(path, 304, tag)
        self.store.resume(key)
        self.get(path, 404, tag)

    def large_queue(self):
        # Create a real 500-entry sealed queue, then inject two synthetic
        # retained windows without dispatching hundreds of worker attempts.
        more = [f'http://192.0.2.{i % 250 + 1}:{9000 + i // 250}' for i in range(500 - len(self.proxies))]
        self.proxies.extend(more)
        add_candidates(self.conn, more, collection_id=self.group, origin='manual')
        key = self.start(cap=3000)
        state = self.segment(lambda i, s: httpx.Response(503, headers={'Retry-After': '60'}), 'paused')
        state['requests'] = 1500
        state['budget_remaining']['requests'] = 1500
        event = state['interruption']
        first = event['windows'][0]
        self.assertEqual(first['pending'], 500)
        first['refusals'][0]['503'] = first['services'][0]['service'] = 500
        last = deepcopy(first)
        last['target'] = 1
        last['refusals'] = [{}, {'503': 500}]
        last['services'].reverse()
        last['services'][0]['passed'] = 500
        event['windows'].append(last)
        event['paths'] = [['C' * 500, ''], ['p' * 500, 'C' * 500]]
        self.save_paths(key, state)
        self.calls.clear()
        return key, state

    def save_paths(self, key, state):
        event = state['interruption']
        event['paths_digest'] = jobs._digest(key, event['digest'], event['windows'], event['paths'])
        self.store.save_checkpoint(key, 'execution', state, emit=False)

    def test_500_rows_five_reads_and_one_watch_validator(self):
        key, state = self.large_queue()
        before = list(self.conn.iterdump())
        sent = []
        output = StringIO()
        send = httpx.AsyncClient.send

        async def record(client, request, **kwargs):
            self.assertEqual((request.method, request.url.path), ('GET', '/v1/jobs/' + key))
            response = await send(client, request, **kwargs)
            self.assertLess(int(response.headers.get('content-length', 0)), 32768)
            sent.append(response)
            return response

        with patch.object(httpx.AsyncClient, 'send', record), self.assertRaisesRegex(watch_jobs.WatchError, 'request_limit'):
            asyncio.run(watch_jobs.watch_jobs([key], paths=1, api_port=self.port, max_requests=6, max_events=501,
                                              wait_s=1, output=output))
        self.assertEqual([r.status_code for r in sent], [200] * 5 + [304])
        self.assertEqual(sent[-1].request.headers['if-none-match'], sent[0].headers['etag'])
        self.assertTrue(all('if-none-match' not in reply.request.headers for reply in sent[:5]))
        report = json.loads(output.getvalue())['path_recovery']
        self.assertEqual(report['counts']['recovered'], 500)
        self.assertEqual([item['item'] for item in report['items']], list(range(1, 501)))
        self.assertLess(len(output.getvalue()), 98304)
        self.assertEqual(self.calls, [])
        self.assertEqual(before, list(self.conn.iterdump()))

    def test_tail_replacement_invalidates_first_etag_and_stops_before_output(self):
        key, state = self.large_queue()
        path = key + '?digest=true&path_service=1'
        first = self.get(path)
        send = httpx.AsyncClient.send

        async def replace_tail(client, request, **kwargs):
            response = await send(client, request, **kwargs)
            if 'path_cursor' not in request.url.params:
                # The original failure of entry 500 changes in place, keeping all counts and page one.
                event = state['interruption']
                event['paths'][0][0] = 'C' * 499 + 'B'
                event['windows'][0]['refusals'][0] = {'503': 499, '502': 1}
                self.save_paths(key, state)
            return response

        with patch.object(httpx.AsyncClient, 'send', replace_tail):
            self.assertEqual(self.cli([key], '--snapshot-paths', '1', status=2), 'stale_snapshot')
        updated = self.get(path, tag=first.headers['etag'])
        self.assertEqual(first.json()['path_recovery']['items'], updated.json()['path_recovery']['items'])
        self.assertNotEqual(first.headers['etag'], updated.headers['etag'])
        out = StringIO()
        result = asyncio.run(watch_jobs.watch_jobs([key], api_port=self.port, snapshot_paths=1, max_requests=5,
                                                   max_events=500, output=out))
        self.assertEqual(result, json.loads(out.getvalue()))
        self.assertEqual(result['path_recovery']['items'][-1]['first_failure'], 'http_502')

    def test_watch_refusal_limits_and_local_key_change_never_publish_a_prefix(self):
        key, _ = self.large_queue()
        for option, value, error in (('--max-events', '499', 'event_limit'), ('--max-bytes', '25000', 'byte_limit'),
                                     ('--max-requests', '4', 'request_limit')):
            self.assertEqual(self.cli([key], '--snapshot-paths', '1', option, value, status=3), error)
        send = httpx.AsyncClient.send
        for expected in ('job_unavailable', 'access_denied'):
            (self.home / 'denylist.txt').write_text('')

            async def refuse(client, request, **kwargs):
                response = await send(client, request, **kwargs)
                if expected == 'job_unavailable':
                    (self.home / 'denylist.txt').write_text('192.0.2.1\n')
                else:
                    os.environ['PROXY_WORKBENCH_KEY'] = 'another-test-key'
                return response

            with patch.object(httpx.AsyncClient, 'send', refuse):
                self.assertEqual(self.cli([key], '--snapshot-paths', '1', status=2), expected)

    def test_malformed_second_page_cannot_print_partial_or_untrusted_fields(self):
        key = self.start()
        self.segment(lambda i, s: 503, 'paused')
        self.resume(lambda i, s: 200, 'succeeded')
        path = key + '?digest=true&path_service=1&path_limit=2'
        first = self.get(path)
        second = self.get(path + '&path_cursor=' + first.json()['path_recovery']['next_cursor'])
        for field, invalid in ((('service',), 2), (('source',), 'a' * 64), (('offset',), True),
                               (('next_cursor',), 'PRIVATE'), (('unavailable_runs',), [1]),
                               (('wait_until',), float('inf')), (('counts', 'recovered'), 0),
                               (('items', 0, 'item'), 2), (('items', 0, 'outcome'), 'still_failing'),
                               (('items', 0, 'last_pass_run'), 1), (('items', 0, 'last_run'), True),
                               (('items', 0, 'first_failure'), 'PRIVATE'), (('items', 0, 'service'), 2)):
            changed = second.json()
            part = changed['path_recovery']
            for name in field[:-1]:
                part = part[name]
            part[field[-1]] = invalid
            replies = [(first.content, first.headers['etag']), (json.dumps(changed).encode(), second.headers['etag'])]
            with self.subTest(field=field), patch.object(watch_jobs._Reader, 'get', side_effect=replies):
                self.assertEqual(self.cli([key], '--snapshot-paths', '1', status=2), 'invalid_response')

    def test_invalid_cli_and_python_combinations_are_local(self):
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            self.assertEqual(self.cli(['a', 'b'], '--paths', '1', status=2), 'invalid_jobs')
            self.assertEqual(self.cli(['a'], '--paths', '1', '--paths', '2', status=2), 'invalid_arguments')
            self.assertEqual(self.cli(['a'], '--snapshot-paths', '0', status=2), 'invalid_limit')
            for args in (dict(snapshot_paths=2), dict(eta=True), dict(snapshot_digest=True), dict(recovery=True),
                         dict(matches=True), dict(resume='local'), dict(format='jsonl')):
                with self.assertRaisesRegex(watch_jobs.WatchError, 'invalid_arguments'):
                    asyncio.run(watch_jobs.watch_jobs(['a'], paths=1, **args))
            for invalid in (True, '1', 21, .5):
                with self.assertRaisesRegex(watch_jobs.WatchError, 'invalid_limit'):
                    asyncio.run(watch_jobs.watch_jobs(['a'], snapshot_paths=invalid))
