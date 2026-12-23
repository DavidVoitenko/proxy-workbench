"""Read the whole common selection through a local listener without releasing other rows."""
import asyncio
import json
import os
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import job_reads as api_job_reads
from proxy_workbench.proxies.jobs import watch
from tests.proxies.own.search import test_servicecommon186 as server, test_snapshot230 as snapshot
from tests.proxies.jobs.test_readwatch213 import FIRST, OWNER, SECOND


class WatchCommon(unittest.TestCase):
    another = snapshot.Snapshot.another
    complete = snapshot.Snapshot.complete
    cli = snapshot.Snapshot.cli
    read = snapshot.Snapshot.read
    service = server.Intersection.service
    one = ('--snapshot-matches', '--intersection-want', '1')
    two = ('--snapshot-matches', '--intersection-want', '2')

    def setUp(self):
        snapshot.Snapshot.setUp(self)
        self.now = int(time.time()) - 1
        server.Intersection.pair(self)

    def test_selects_slowest_of_each_pair_and_earliest_expiry_in_one_read(self):
        data, = self.cli(*self.one, '--sort', 'latency', '--max-requests', '1', '--min-valid-seconds', '30')
        self.assertEqual(data['type'], 'matches.intersection')
        self.assertEqual((data['ready'], data['found'], data['missing'], data['at_limit']), (True, 1, 0, True))
        item, = data['items']
        self.assertEqual((item['proxy'], item['valid_until'], item['latency_ms']), (SECOND, self.now + 80, 7))
        self.assertNotIn(FIRST, json.dumps(data))
        self.assertNotIn('job_id', item)
        rows, = self.cli(*self.two, '--format', 'jsonl')
        self.assertEqual([r['proxy'] for r in rows['items']], [FIRST, SECOND])
        self.assertNotIn('latency_ms', rows['items'][0])

    def test_shortfall_and_distinct_prefixes_contain_only_counts(self):
        result, = self.cli(*self.two, '--max-latency-ms', '9', expected=4)
        self.assertEqual(self.error, 'match_shortfall')
        self.assertEqual((result['ready'], result['found'], result['missing'], result['items']), (False, 1, 1, []))
        self.assertNotIn('192.0.2.', json.dumps(result))
        result, = self.cli(*self.one, '--sort', 'latency', '--match-limit', '1', expected=4)
        self.assertEqual((result['at_limit'], result['found'], result['items']), (True, 0, []))
        result, = self.cli(*self.one, '--stable-only', expected=4)
        self.assertTrue(result['stable_only'])
        self.assertEqual(result['items'], [])

    def test_typed_conditional_read_recomputes_expiry_and_omits_addresses_from_repr(self):
        async def run():
            opts = dict(api_port=self.port, intersection_want=2, min_valid_seconds=60, sort='latency')
            data = await watch.read_match_intersection(self.ids, **opts)
            self.assertIsInstance(data, watch.CommonMatches)
            self.assertTrue(data.ready)
            self.assertIsNotNone(data.etag)
            self.assertEqual([i.latency_ms for i in data.items], [7, 15])
            self.assertNotIn('192.0.2.', repr((data, data.items)))
            self.assertNotIn(data.etag, repr(data))
            result = await watch.read_match_intersection(self.ids, etag=data.etag, wait_s=.02, **opts)
            self.assertEqual(result, watch.NotModified(data.etag))
            self.now += 20
            with patch.object(time, 'time', return_value=self.now):
                short = await watch.read_match_intersection(self.ids, etag=data.etag, **opts)
            self.assertFalse(short.ready)
            self.assertEqual((short.found, short.missing, short.items), (1, 1, ()))
        asyncio.run(run())

    def test_incomplete_release_or_old_api_cannot_publish_ordinary_lists(self):
        ordinary = self.read('&matches=true').json()
        with patch.object(api_job_reads, 'progress_matches', return_value=ordinary):
            self.assertEqual(self.cli(*self.one, expected=2), [])
        for change in (dict(ready=False), dict(at_limit=0), dict(found=True), dict(missing=1),
                       dict(as_of=int(time.time()) + 600)):
            data = self.read(server.ONE).json()
            data['intersection'].update(change)
            with self.subTest(change=change), patch.object(api_job_reads, 'progress_matches', return_value=data):
                self.assertEqual(self.cli(*self.one, expected=2), [])
        self.assertEqual(self.cli(*self.one, key='limited', expected=2), [])
        self.assertEqual(self.cli(*self.one, key='foreign', expected=2), [])

    def test_local_expiry_or_key_change_before_output(self):
        with patch.object(time, 'time', return_value=self.now + 80):
            self.assertEqual(self.cli(*self.two, expected=2), [])
            self.assertEqual(self.error, 'matches_expired')
        encode = watch._line
        def withdraw(item):
            os.environ['PROXY_WORKBENCH_KEY'] = 'another'
            return encode(item)
        with patch.object(watch, '_line', side_effect=withdraw):
            self.assertEqual(self.cli(*self.two, expected=2), [])
            self.assertEqual(self.error, 'access_denied')
        self.assertEqual(os.environ['PROXY_WORKBENCH_KEY'], OWNER)

    def test_incompatible_inputs_refused_without_io(self):
        with patch.object(httpx.AsyncClient, 'send', side_effect=AssertionError):
            for args in (self.one[1:], self.one + ('--until-unique', '1'), self.one + ('--intersection-want', '1'),
                         self.two + ('--match-limit', '1'), self.one + ('--min-per-job', '1'),
                         self.one + ('--resume-matches', 'never'), self.one + ('--match-checkpoint', 'never')):
                with self.subTest(args=args):
                    self.assertEqual(self.cli(*args, expected=2), [])
            for jobs, want in ((self.ids[:1], 1), (self.ids, 501), (self.ids, True),
                               ([f'job-{n}' for n in range(9)], 1)):
                with self.assertRaises(watch.WatchError):
                    asyncio.run(watch.read_match_intersection(jobs, intersection_want=want))
