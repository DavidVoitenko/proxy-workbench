"""Private group selections through watch-jobs and the loopback HTTP server."""
import asyncio
from contextlib import contextmanager
from io import StringIO
import json
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import job_reads as api_job_reads, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import watch as watch_jobs
from tests.proxies.jobs import test_quota235 as quota
from tests.proxies.own.search import test_snapshot230 as prior
from tests.proxies.jobs.test_progress225 import timings
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


class CompactWait(unittest.TestCase):
    setUp = prior.Snapshot.setUp
    read = prior.Snapshot.read
    another = prior.Snapshot.another
    complete = prior.Snapshot.complete
    done = prior.Snapshot.done
    cli = prior.Snapshot.cli
    prepare = quota.QuotaWait.prepare
    one = ('--snapshot-matches', '--until-unique', '1')
    two = quota.QuotaWait.two

    @contextmanager
    def record(self):
        send = httpx.AsyncClient.send
        calls = []

        async def observe(client, request, **kwargs):
            self.assertEqual((request.method, request.url.path), ('GET', '/v1/jobs/progress'))
            response = await send(client, request, **kwargs)
            calls.append((request, response))
            return response

        with patch.object(httpx.AsyncClient, 'send', observe):
            yield calls

    def test_only_winners_fit_budget_even_with_all_filters(self):
        self.prepare((FIRST, SECOND, quota.THIRD), (FIRST, quota.FOURTH, quota.FIFTH))
        timings(self.conn, list(zip((1, 2, 3, 4, 5), (FIRST, SECOND, quota.THIRD, quota.FOURTH, quota.FIFTH))))
        filters = '&matches=true&match_limit=3&sort=latency&max_latency_ms=5&min_valid_seconds=60'
        raw = self.read(filters + '&until_unique=2&min_per_job=1')
        budget = len(raw.content)
        self.assertLess(budget, len(self.read(filters).content))
        with self.record() as calls:
            result, = self.cli(*self.two, '--match-limit', '3', '--min-valid-seconds', '60',
                               '--sort', 'latency', '--max-latency-ms', '5', '--max-bytes', str(budget))
        (request, response), = calls
        expected = dict(ids=','.join(self.ids), matches='true', match_limit='3', sort='latency',
                        max_latency_ms='5.0', min_valid_seconds='60', until_unique='2', min_per_job='1')
        self.assertEqual(dict(request.url.params), expected)
        self.assertEqual(response.num_bytes_downloaded, budget)
        self.assertEqual(dict(result, ready=True), raw.json()['union'])
        self.assertEqual(self.cli(*self.two, '--match-limit', '3', '--min-valid-seconds', '60',
                                  '--sort', 'latency', '--max-latency-ms', '5', '--max-bytes', str(budget-1),
                                  expected=3), [])
        self.assertEqual(self.error, 'byte_limit')

    def test_unknown_query_parameters_retry_once_with_original_limits_and_no_validator(self):
        self.done(0)
        self.done(1)
        parse = apiv1.parse_query_fields

        def previous(fields, query, **kwargs):
            return parse([f for f in fields if f.name not in ('until_unique', 'min_per_job')], query, **kwargs)

        path = self.home / 'legacy.wait'
        with patch.object(apiv1, 'parse_query_fields', previous), self.record() as calls:
            result, = self.cli(*self.two, '--min-valid-seconds', '60', '--match-checkpoint', str(path),
                               '--max-requests', '2', '--retries', '0')
        self.assertEqual([response.status_code for _, response in calls], [400, 200])
        (first, error), (second, success) = calls
        self.assertEqual(dict(first.url.params), dict(second.url.params, until_unique='2', min_per_job='1'))
        self.assertEqual(dict(second.url.params), dict(ids=','.join(self.ids), matches='true', match_limit='2',
                                                      min_valid_seconds='60'))
        self.assertNotIn('if-none-match', second.headers)
        self.assertEqual([r['proxy'] for r in result['items']], [FIRST, SECOND])
        saved = json.loads(path.read_text())
        self.assertTrue(saved['closed'])
        self.assertEqual(saved['requests'], 0)
        self.assertGreater(error.num_bytes_downloaded, 0)
        self.assertEqual(saved['budget'], 8 * 1024**2 - error.num_bytes_downloaded - success.num_bytes_downloaded)

    def test_no_fallback_after_denial_or_other_validation_errors(self):
        self.done(0)
        self.done(1)
        for key in ('foreign', 'limited'):
            with self.record() as calls:
                self.assertEqual(self.cli(*self.one, key=key, expected=2), [])
            self.assertEqual(len(calls), 1)
        for fields in (['sort'], ['min_per_job'], ['until_unique', 'match_limit'], []):
            error = apiv1.ApiError('E_VALIDATION_UNKNOWN_FIELD', details=dict(where='query', fields=fields))
            with self.record() as calls, patch.object(api_job_reads, 'progress_matches', side_effect=error):
                self.assertEqual(self.cli(*self.one, expected=2), [])
            self.assertEqual(len(calls), 1)

    def test_untrusted_union_never_delivers_a_partial_or_invalid_measurement(self):
        self.done(0)
        self.done(1)
        timings(self.conn, [(11, FIRST), (5, SECOND)])
        page = self.read('&matches=true&until_unique=2&min_per_job=1&sort=latency').json()
        union = page['union']
        first, last = union['items']
        args = (*self.two, '--sort', 'latency', '--max-latency-ms', '11', '--min-valid-seconds', '30')
        for obj, updates in (
            (page, dict(visible=1)), (page, dict(match_scope='bad')), (page, dict(union=None)),
            (page['items'][0], dict(matches={})), (page['items'][1], dict(status=404)),
            (page['items'][1]['progress'], dict(last_seq=True)),
            (union, dict(ready=1)), (union, dict(ready=False)), (union, dict(type='matches')),
            (union, dict(found=True)), (union, dict(missing=1)), (union, dict(reused=1)),
            (union, dict(as_of=self.now-500)), (union, dict(items=[last, first])),
            (last, dict(job_id='other')), (last, dict(job_id=first['job_id'])),
            (last, dict(proxy=first['proxy'])), (last, dict(proxy='http://user:secret@192.0.2.9:8080')),
            (last, dict(valid_until=self.now+30)), (last, dict(latency_ms=12)), (last, dict(country='BAD')),
        ):
            with (self.subTest(field=list(updates)), patch.dict(obj, updates), self.record() as calls,
                  patch.object(api_job_reads, 'progress_matches', return_value=page)):
                self.assertEqual(self.cli(*args, expected=2), [])
                self.assertEqual(len(calls), 1)
        with (patch.dict(first, dict(note='private-note')),
              patch.object(api_job_reads, 'progress_matches', return_value=page)):
            result, = self.cli(*args)
        self.assertNotIn('note', result['items'][0])
        self.assertNotIn('ready', result)

    def test_default_order_and_per_job_read_cap_are_verified(self):
        self.done(0)
        self.done(1)
        page = self.read('&matches=true&until_unique=2&match_limit=1').json()
        first, last = page['union']['items']
        for obj, updates in ((page['union'], dict(items=[last, first])), (last, dict(job_id=first['job_id']))):
            with patch.dict(obj, updates), patch.object(api_job_reads, 'progress_matches', return_value=page):
                self.assertEqual(self.cli('--snapshot-matches', '--until-unique', '2', '--match-limit', '1',
                                          expected=2), [])
                self.assertEqual(self.error, 'invalid_response')

    def test_incomplete_union_cannot_disclose_or_invent_results(self):
        self.done(0)
        page = self.read('&matches=true&until_unique=2').json()
        item = self.read('&matches=true&until_unique=1').json()['union']['items'][0]
        for updates in (dict(items=[item]), dict(found=2, missing=0), dict(reused=1), dict(ready=True)):
            with patch.dict(page['union'], updates), patch.object(api_job_reads, 'progress_matches', return_value=page):
                self.assertEqual(self.cli('--snapshot-matches', '--until-unique', '2', expected=2), [])
                self.assertEqual(self.error, 'invalid_response')

    def test_finished_job_can_supply_its_share_while_peer_still_needs_a_result(self):
        self.complete(FIRST)
        self.complete(SECOND)
        self.store.finish(self.job)
        self.assertEqual(self.cli(*self.two, '--max-requests', '1', expected=3), [])
        self.assertEqual(self.error, 'request_limit')
        send = httpx.AsyncClient.send

        async def reuse(client, request, **kwargs):
            reply = await send(client, request, **kwargs)
            if 'until_unique' in request.url.params:
                job = self.ids[1]
                endpoint = db.endpoint_id(SECOND)
                self.store.start(job)
                self.store.claim(job, item_id=endpoint)
                self.store.finish_item(job, endpoint, 'done', observation_id=endpoint)
                self.store.finish(job)
            return reply

        with patch.object(httpx.AsyncClient, 'send', reuse), self.record() as calls:
            result, = self.cli(*self.two, '--max-requests', '2')
        self.assertEqual([r['job_id'] for r in result['items']], self.ids)
        (first, _), (second, _) = calls
        self.assertEqual(dict(first.url.params), dict(second.url.params, until_unique='2', min_per_job='1'))
        self.assertNotIn('if-none-match', second.headers)

    def test_mixed_terminal_conflict_requires_a_fresh_whole_group(self):
        live = self.ids[-1]
        self.prepare((FIRST,), (FIRST,), (SECOND, quota.THIRD, quota.FOURTH))
        self.ids.append(live)
        with self.record() as calls:
            self.assertEqual(self.cli('--snapshot-matches', '--until-unique', '4', '--min-per-job', '1',
                                      '--max-requests', '2', expected=4), [])
        self.assertEqual(self.error, 'match_shortfall')
        (first, _), (second, _) = calls
        self.assertEqual(dict(first.url.params), dict(second.url.params, until_unique='4', min_per_job='1'))
        self.assertNotIn('if-none-match', second.headers)

    def test_locally_expired_winner_replaced_without_reusing_tag(self):
        self.complete(FIRST, lifetime=45)
        self.store.finish(self.job)
        self.done(1)
        with self.record() as calls:
            result, = self.cli(*self.one, '--min-valid-seconds', '30', '--max-requests', '2')
        self.assertEqual([r['proxy'] for r in result['items']], [SECOND])
        (first, _), (second, _) = calls
        self.assertEqual(dict(first.url.params), dict(second.url.params, until_unique='1'))
        self.assertNotIn('if-none-match', second.headers)

    def test_resume_reauthorizes_compact_wait_and_keeps_secrets_out_of_checkpoint(self):
        self.done(0)
        path = self.home / 'compact.wait'
        with (patch.object(watch_jobs, '_deliver_snapshot', side_effect=asyncio.CancelledError),
              self.assertRaises(asyncio.CancelledError)):
            asyncio.run(watch_jobs.watch_jobs(self.ids, api_port=self.port, snapshot_matches=True,
                                              until_unique=2, max_requests=3, max_seconds=60, wait_s=1,
                                              match_checkpoint=path, output=StringIO()))
        saved = path.read_text()
        for marker in (*self.ids, OWNER, FIRST, SECOND, 'W/"'):
            self.assertNotIn(marker, saved)
        self.done(1)
        with self.record() as calls:
            result, = self.cli('--snapshot-matches', '--until-unique', '2', '--max-requests', '3',
                               '--max-seconds', '60', '--resume-matches', str(path))
        (request, _), = calls
        self.assertEqual(request.url.params['until_unique'], '2')
        self.assertNotIn('if-none-match', request.headers)
        self.assertEqual([row['proxy'] for row in result['items']], [FIRST, SECOND])
        final = json.loads(path.read_text())
        self.assertTrue(final['closed'])
        self.assertEqual(final['requests'], 1)
        self.assertEqual(final['deadline'], json.loads(saved)['deadline'])
