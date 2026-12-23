"""Typed private selections over the authenticated loopback control API."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import FrozenInstanceError, replace
from io import StringIO
import os
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import job_reads as api_job_reads, v1 as apiv1
from proxy_workbench.proxies.own.search import api as private_find_api
from proxy_workbench.proxies.jobs.watch import MatchItem, MatchUnion, NotModified, WatchError, read_match_union
from tests.proxies.jobs import test_quota235 as quota
from tests.proxies.own.search import test_snapshot230 as prior
from tests.web.api import test_watcher237 as watcher
from tests.proxies.jobs.test_progress225 import timings
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


class PrivateSDK(unittest.TestCase):
    setUp = prior.Snapshot.setUp
    another = prior.Snapshot.another
    complete = prior.Snapshot.complete
    done = prior.Snapshot.done
    read = prior.Snapshot.read
    prepare = quota.QuotaWait.prepare
    record = watcher.CompactWait.record

    def fetch(self, **options):
        options = {'until_unique': 2, 'api_port': self.port, **options}
        ids = options.pop('job_ids', self.ids)
        out, err = StringIO(), StringIO()
        try:
            with redirect_stdout(out), redirect_stderr(err):
                return asyncio.run(read_match_union(ids, **options))
        finally:
            self.assertEqual((out.getvalue(), err.getvalue()), ('', ''))

    def test_one_compact_request_preserves_the_assigned_measurements_and_order(self):
        self.prepare((FIRST, SECOND, quota.THIRD), (FIRST, quota.FOURTH))
        timings(self.conn, [(1, FIRST), (3, SECOND), (2, quota.THIRD), (8, quota.FOURTH)])
        with self.record() as calls:
            result = self.fetch(min_per_job=1, match_limit=3, min_valid_seconds=90,
                                sort='latency', max_latency_ms=3.5)
        (request, response), = calls
        self.assertEqual(dict(request.url.params), dict(ids=','.join(self.ids), matches='true',
                         until_unique='2', min_per_job='1', match_limit='3', min_valid_seconds='90',
                         sort='latency', max_latency_ms='3.5'))
        self.assertNotIn('if-none-match', request.headers)
        self.assertIsInstance(result, MatchUnion)
        self.assertEqual(result.etag, response.headers['etag'])
        self.assertTrue(result.ready)
        self.assertEqual((result.as_of, result.found, result.missing, result.reused), (self.now, 2, 0, 1))
        self.assertIsInstance(result.items, tuple)
        first, last = result.items
        self.assertIsInstance(first, MatchItem)
        self.assertEqual([(m.job_id, m.proxy, m.latency_ms, m.reused) for m in result.items],
                         [(self.ids[1], FIRST, 1, True), (self.ids[0], quota.THIRD, 2, False)])
        self.assertLessEqual(first.checked_at, result.as_of)
        self.assertGreater(last.valid_until, self.now + 90)
        with self.assertRaises(FrozenInstanceError):
            first.proxy = SECOND
        for secret in (*self.ids, FIRST, quota.THIRD, OWNER, 'private-note', result.etag):
            self.assertNotIn(secret, repr(result) + repr(result.items))

    def test_shortfall_304_then_new_selection_and_loss_of_membership(self):
        self.done(0)
        with self.record() as calls:
            short = self.fetch()
            self.assertFalse(short.ready)
            self.assertEqual((short.found, short.missing, short.reused, short.items), (1, 1, 0, ()))
            unchanged = self.fetch(etag=short.etag, wait_s=.02)
            self.assertEqual(unchanged, NotModified(short.etag))
            self.assertFalse(hasattr(unchanged, 'items'))
            self.done(1)
            full = self.fetch(etag=unchanged.etag)
            self.assertEqual([m.proxy for m in full.items], [FIRST, SECOND])
            self.assertIsNone(full.items[0].latency_ms)
            self.assertEqual(self.fetch(etag=full.etag), NotModified(full.etag))
            self.conn.execute('DELETE FROM membership WHERE collection_id=?', (self.group,))
            self.conn.commit()
            empty = self.fetch(etag=full.etag)
            self.assertEqual((empty.ready, empty.items, empty.missing), (False, (), 2))
        self.assertEqual([r.status_code for _, r in calls], [200, 304, 200, 304, 200])
        self.assertEqual(calls[1][0].headers['if-none-match'], short.etag)
        self.assertEqual(calls[1][0].url.params['wait_s'], '0.02')

    def test_minimum_conflict_is_a_shortfall_even_with_enough_addresses(self):
        self.prepare((FIRST,), (FIRST,), (SECOND, quota.THIRD))
        full = self.fetch(until_unique=3)
        short = self.fetch(until_unique=3, min_per_job=1, etag=full.etag)
        self.assertTrue(full.ready)
        self.assertFalse(short.ready)
        self.assertEqual((short.found, short.missing, short.items), (3, 0, ()))
        self.assertNotEqual(short.etag, full.etag)

    def test_every_read_reauthorizes_the_entire_group_and_never_falls_back(self):
        self.done(0)
        self.done(1)
        tag = self.fetch().etag
        with self.record() as calls:
            with self.assertRaisesRegex(WatchError, '^job_unavailable$'):
                self.fetch(job_ids=[self.job, 'missing'], etag=tag)
            with self.assertRaisesRegex(WatchError, '^invalid_limit$'):
                self.fetch(until_unique=5)
            with patch.dict(os.environ, PROXY_WORKBENCH_KEY='foreign'):
                with self.assertRaisesRegex(WatchError, '^job_unavailable$'):
                    self.fetch(etag=tag)
            self.keys.principals[OWNER] = replace(self.keys.principals[OWNER], permissions=frozenset({'jobs.read'}))
            with self.assertRaisesRegex(WatchError, '^access_denied$'):
                self.fetch(etag=tag)
        self.assertEqual([r.status_code for _, r in calls], [404, 400, 404, 403])

    def test_expiration_in_transit_rejects_every_item(self):
        self.complete(FIRST, lifetime=75)
        self.store.finish(self.job)
        self.done(1)
        with self.record() as calls, self.assertRaisesRegex(WatchError, '^matches_expired$'):
            self.fetch(min_valid_seconds=30)
        self.assertEqual(len(calls), 1)

    def test_revocation_during_selection_and_legacy_listener_return_no_results(self):
        self.done(0)
        self.done(1)
        original = private_find_api.matches

        def revoke(*args, **kwargs):
            answer = original(*args, **kwargs)
            owner = self.keys.principals[OWNER]
            self.keys.principals[OWNER] = replace(owner, permissions=owner.permissions - {'read.results.detail'})
            return answer

        legacy = apiv1.ApiError('E_VALIDATION_UNKNOWN_FIELD', details=dict(where='query', fields=['until_unique']))
        with self.record() as calls:
            with (patch.object(api_job_reads, 'progress_matches', side_effect=legacy),
                  self.assertRaisesRegex(WatchError, '^request_refused$')):
                self.fetch()
            with (patch.object(private_find_api, 'matches', revoke),
                  self.assertRaisesRegex(WatchError, '^access_denied$')):
                self.fetch()
        self.assertEqual([r.status_code for _, r in calls], [400, 403])

    def test_untrusted_body_is_checked_before_returning_any_address(self):
        self.done(0)
        self.done(1)
        timings(self.conn, [(2, FIRST), (8, SECOND)])
        page = self.read('&matches=true&until_unique=2&sort=latency').json()
        union = page['union']
        first, last = union['items']
        for obj, changes in (
            (page['totals'], dict(total=True)), (page, dict(match_scope='bad')),
            (page['items'][1], dict(id='another-job')), (union, dict(ready=False)),
            (union, dict(missing=1)), (union, dict(items=[last, first])),
            (last, dict(job_id=first['job_id'])), (last, dict(proxy=FIRST)),
            (last, dict(proxy='http://user:secret@192.0.2.9:80')), (last, dict(latency_ms=9)),
            (last, dict(valid_until=self.now + 30)), (last, dict(reused=True)),
        ):
            with (self.subTest(field=list(changes)), patch.dict(obj, changes),
                  patch.object(api_job_reads, 'progress_matches', return_value=page),
                  self.assertRaisesRegex(WatchError, '^invalid_response$')):
                self.fetch(sort='latency', min_per_job=1, max_latency_ms=8, min_valid_seconds=30)

    def test_unmatched_304_is_an_error(self):
        tag = self.fetch().etag
        send = httpx.AsyncClient.send

        async def corrupt(client, request, **kwargs):
            response = await send(client, request, **kwargs)
            self.assertEqual(response.status_code, 304)
            del response.headers['etag']
            return response

        with patch.object(httpx.AsyncClient, 'send', corrupt), self.assertRaisesRegex(WatchError, '^request_refused$'):
            self.fetch(etag=tag)

    def test_untagged_200_replaces_the_previous_validator(self):
        tag = self.fetch().etag
        self.done(0)
        self.done(1)
        send = httpx.AsyncClient.send

        async def untagged(client, request, **kwargs):
            response = await send(client, request, **kwargs)
            self.assertEqual(response.status_code, 200)
            del response.headers['etag']
            return response

        with patch.object(httpx.AsyncClient, 'send', untagged):
            result = self.fetch(etag=tag)
        self.assertTrue(result.ready)
        self.assertIsNone(result.etag)

    def test_invalid_options_and_missing_key_fail_before_http(self):
        with self.record() as calls:
            for options in (dict(job_ids=[]), dict(job_ids=[self.job] * 2), dict(job_ids=[OWNER]),
                            dict(api_port=True), dict(until_unique=None), dict(until_unique=True),
                            dict(until_unique=3, match_limit=1), dict(min_per_job=2),
                            dict(min_valid_seconds=None), dict(min_valid_seconds=86401), dict(sort='other'),
                            dict(max_latency_ms=float('nan')), dict(wait_s=15.1), dict(etag='*'),
                            dict(etag='W/"' + 'a' * 32 + '"\r\nPrivate: secret')):
                with self.subTest(field=list(options)), self.assertRaises(WatchError):
                    self.fetch(**options)
            with patch.dict(os.environ, PROXY_WORKBENCH_KEY=''), self.assertRaisesRegex(WatchError, '^key_required$'):
                self.fetch()
        self.assertEqual(calls, [])
