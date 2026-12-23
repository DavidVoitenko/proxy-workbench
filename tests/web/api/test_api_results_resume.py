"""Reconnect to committed SSE results as jobs and collection membership change."""
import asyncio
from contextlib import asynccontextmanager
import json
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from tests.proxies.checks import test_api_combined_run as fixture
from tests.support.offline_guard import offline_network
from tests.web.api.test_apiv1_service import ADMIN, get


class ResultsResume(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.case = fixture.CombinedRun()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def page(self, path, *, cursor='', limit=100, key=ADMIN.key_id, expected=200):
        query = f'limit={limit}&history=true'
        if cursor:
            query += '&cursor=' + cursor
        response = get(self.case.api, path + '/results', key=key, query=query)
        self.assertEqual(response.status_code, expected, response.body)
        if expected != 200:
            self.assertIsNone(response.stream)
            return response.json()
        rows = []
        for frame in response.stream:
            event = json.loads(frame.split('data: ', 1)[1])
            self.assertEqual(event['type'], 'check.result')
            self.assertEqual(event['job_id'], path.rsplit('/', 1)[1])
            token = frame.splitlines()[0].removeprefix('id: ')
            self.assertEqual(apiv1.decode_cursor(token)[:2], ('results:' + event['job_id'], event['seq']))
            rows.append((token, event['data']))
        return rows

    def two_jobs(self):
        case = self.case
        case.api = apiv1.ApiV1(api.WorkbenchService(case.home), case.keys, apiv1.ApiConfig(max_event_history=2))
        case.addCleanup(case.api.service._progress_version.close)
        case.submit()
        case.execute('succeeded')
        first = case.path
        case.submit('reuse')
        case.execute('succeeded')
        return first, case.path

    def test_a_full_prior_stream_cannot_evict_the_first_cursor_of_the_next_job(self):
        first, second = self.two_jobs()
        older, newer = self.page(first)
        one, = self.page(second, limit=1)
        self.assertTrue(one[1]['reused'])
        self.page(second, cursor=newer[0], expected=400)
        self.page(second, cursor=one[0], key='other', expected=404)
        self.assertEqual(self.page(first, cursor=older[0], expected=409)['error']['code'], 'E_CONFLICT_REVISION')
        two, = self.page(second, cursor=one[0], limit=1)
        self.assertNotEqual(one[1]['proxy'], two[1]['proxy'])
        self.assertEqual(self.page(second, cursor=two[0]), [])

    def test_eviction_tracks_delivery_order_even_when_jobs_interleave(self):
        first, second = self.two_jobs()
        a, = self.page(first, limit=1)
        b, = self.page(second, limit=1)
        c, = self.page(first, cursor=a[0], limit=1)
        self.page(first, cursor=a[0], expected=409)
        d, = self.page(second, cursor=b[0], limit=1)
        self.assertEqual(a[1]['proxy'], b[1]['proxy'])
        self.assertEqual(c[1]['proxy'], d[1]['proxy'])
        self.assertEqual(self.page(first, cursor=c[0]), [])

    def pause_after_first_list(self):
        case = self.case
        case.sources.return_value = [fixture.FIRST, fixture.SECOND]

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            if url == fixture.SECOND:
                async with asyncio.timeout(3):
                    while case.store.progress(case.job_id).finished < 2:
                        await asyncio.sleep(.01)
                    await case.interrupt()
            async with case.feed(client, url, *args, **kwargs) as result:
                yield result

        case.submit(check_as_collected=True, reuse_fresh=False, collect_budget={'max_requests': 3})
        with patch.object(fixture.p, '_source_stream', feed):
            case.execute('paused')
        self.assertEqual(case.checks, [fixture.A, fixture.B])

    def test_resume_after_a_pause_and_restart_follows_new_batches_without_replay(self):
        self.pause_after_first_list()
        case = self.case
        first, = self.page(case.path, limit=1)
        case.restart_api()
        self.assertEqual(case.post(case.path + '/resume', 'resume').status_code, 200)
        case.execute('succeeded')
        later = self.page(case.path, cursor=first[0], limit=2)
        self.assertEqual([row['proxy'] for _, row in (first, *later)], case.checks)
        self.assertEqual(case.checks, [fixture.A, fixture.B, fixture.C])
        self.assertEqual(self.page(case.path, cursor=later[-1][0]), [])

    def test_cancel_keeps_only_already_committed_live_members(self):
        self.pause_after_first_list()
        case = self.case
        first, = self.page(case.path, limit=1)
        self.assertEqual(case.post(case.path + '/cancel', 'cancel').status_code, 200)
        second, = self.page(case.path, cursor=first[0])
        self.assertEqual(second[1]['proxy'], fixture.B)
        remove = f'/v1/collections/{case.group}/members/{db.endpoint_id(fixture.B)}'
        reply = case.api.handle(apiv1.Request('DELETE', remove, headers={
            'Host': '127.0.0.1', 'Idempotency-Key': 'remove', 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(reply.status_code, 200, reply.body)
        self.assertEqual(self.page(case.path, cursor=first[0]), [])

    def test_inconsistent_observation_is_skipped_without_losing_the_next_verdict(self):
        case = self.case
        case.sources.return_value = [fixture.FIRST, fixture.SECOND]
        case.submit()
        case.execute('succeeded')
        first, = self.page(case.path, limit=1)
        case.conn.execute("UPDATE observations SET verdict=json_set(verdict, '$.job_id', 'other-job') "
                          "WHERE endpoint_id=?", (db.endpoint_id(fixture.B),))
        case.conn.commit()
        last, = self.page(case.path, cursor=first[0], limit=1)
        self.assertEqual(last[1]['proxy'], fixture.C)

    def test_out_of_range_cursor_is_rejected_before_streaming_after_restart(self):
        case = self.case
        case.submit()
        case.execute('succeeded')
        case.restart_api()
        for seq in (-1, 0, 2**64):
            with self.subTest(seq=seq):
                cursor = apiv1.encode_cursor('results:' + case.job_id, seq)
                self.page(case.path, cursor=cursor, expected=400)

    def test_expired_cursor_cannot_reveal_hidden_or_missing_job_or_fetch_rows(self):
        first, second = self.two_jobs()
        older, newer = self.page(first)
        self.page(second, limit=1)
        missing = '/v1/jobs/missing'
        with patch.object(fixture.jobs.JobStore, 'result_events', side_effect=AssertionError), \
                patch.object(fixture.jobs.JobStore, 'recheck_hint', side_effect=AssertionError), \
                patch.object(self.case.api.history, 'record', side_effect=AssertionError):
            self.page(first, cursor=older[0], expected=409)
            self.page(first, cursor=older[0], key='other', expected=404)
            self.page(first, cursor=newer[0], key='other', expected=404)
            self.page(missing, cursor=apiv1.encode_cursor('results:missing', 6), key='other', expected=404)
            # A system-stream selector must not bypass the job scope check
            # and reveal whether a results cursor has expired.
            stream_id, _, _ = apiv1.decode_cursor(older[0])
            alias = get(self.case.api, '/v1/events', key='other', query=f'stream={stream_id}&cursor={older[0]}')
            self.assertEqual(alias.status_code, 400, alias.body)
            self.assertIsNone(alias.stream)
            for path in (first, missing):
                self.page(path, cursor='bad-cursor', key='other', expected=400)
                self.page(path, cursor=apiv1.encode_cursor('results:unrelated', 6), key='other', expected=400)
        self.assertEqual(self.page(first, cursor=newer[0]), [])

    def test_retry_has_its_own_cursor_and_does_not_extend_original_results(self):
        case = self.case
        case.submit(check_as_collected=True, budget={'max_requests': 1})
        first = case.execute('partial')
        self.assertEqual((first['checked'], first['progress']['unfinished']), (1, 1))
        parent = case.path
        original, = self.page(parent)
        retry = case.post(parent + '/retry', 'retry')
        self.assertEqual(retry.status_code, 202, retry.body)
        case.job_id = retry.json()['job_id']
        case.path = '/v1/jobs/' + case.job_id
        detail = case.execute('succeeded')
        self.assertEqual((detail['requests'], detail['checked'], detail['progress']['unfinished']), (1, 1, 0))
        self.assertEqual(detail['budget_remaining']['requests'], 0)
        self.assertEqual(case.reads, [fixture.FIRST])
        case.restart_api()
        self.page(case.path, cursor=original[0], expected=400)
        self.assertEqual(self.page(parent, cursor=original[0]), [])
        child, = self.page(case.path)
        self.page(parent, cursor=child[0], expected=400)
        self.assertCountEqual([original[1]['proxy'], child[1]['proxy']], [fixture.A, fixture.B])

    def test_larger_than_one_internal_page_preserves_the_next_cursor(self):
        case = self.case
        addresses = [f'http://192.0.2.{i}:8080' for i in range(1, 38)]
        body = ('\n'.join(addresses) + '\n').encode()
        with patch.dict(fixture.BODY, {fixture.FIRST: body}):
            case.submit()
            case.execute('succeeded')
        page = self.page(case.path, limit=33)
        self.assertEqual(len(page), 33)
        later = self.page(case.path, cursor=page[-1][0], limit=9)
        self.assertEqual([x['proxy'] for _, x in page + later], case.checks)
        self.assertEqual(len(set(token for token, _ in page + later)), len(addresses))
        self.assertEqual(self.page(case.path, cursor=later[-1][0]), [])

    def test_repeated_delivery_and_stream_count_do_not_expand_history_limits(self):
        history = apiv1.EventHistory(2)
        for _ in range(4):
            history.record('one', 5)
            history.record('two', 5)
        history.record('two', 5)
        self.assertIs(history.known('one', 5), True)
        history.record('three', 5)
        self.assertIs(history.known('one', 5), False)
        self.assertIs(history.known('two', 5), True)
        for number in range(64):
            history.record(str(number), number + 1)
        self.assertIsNone(history.known('one', 5))
        self.assertIsNone(history.known('three', 5))
        self.assertIs(history.known('63', 64), True)
        self.assertIs(history.known('61', 62), False)
