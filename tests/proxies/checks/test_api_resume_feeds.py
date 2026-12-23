"""Resuming a collection spends the last request on unfinished work."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
import json
from pathlib import Path
import socket
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys, get
from tests.support.workbench_support import add_candidate, store_profile


FIRST = 'https://first.invalid/private-list'
SLOW = 'https://slow.invalid/private-list'
CHANGED = 'https://first.invalid/replacement'
EXISTING, A, B, C = [f'http://192.0.2.{i}:8080' for i in range(1, 5)]
BODIES = {FIRST: f'{EXISTING}\n{A}\n'.encode(), SLOW: f'{B}\n'.encode(), CHANGED: f'{C}\n'.encode()}


class ResumeFeeds(unittest.TestCase):
    def setUp(self):
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.wb = self.enterContext(p.Workbench(self.home))
        self.group = db.create_collection(self.wb.conn, 'Selected')
        add_candidate(self.wb.conn, EXISTING, collection_id=self.group)
        store_profile(self.wb.conn, 'fixture', {'targets': [{'url': 'https://service.invalid/'}]})
        self.wb.conn.commit()
        self.api = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))
        self.addCleanup(self.api.service._progress_version.close)
        self.first_url = FIRST
        self.calls = []
        self.waiting = asyncio.Event()
        self.enterContext(patch.object(p, 'resolve_collect_sources', self.sources))
        self.enterContext(patch.object(p, '_source_stream', self.feed))
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))

    def sources(self, args):
        # Reconstruct the plans on each invocation as a new worker would.
        return [p.SourcePlan('private-first', self.first_url), p.SourcePlan('private-slow', SLOW)]

    @asynccontextmanager
    async def feed(self, client, url, *args, **kwargs):
        self.calls.append(url)
        if url == SLOW and not self.waiting.is_set():
            self.waiting.set()
            await asyncio.Future()  # only the first attempt stalls
        if url == FIRST:
            await self.waiting.wait()
        if url == CHANGED:
            self.assertNotIn('If-None-Match', kwargs.get('headers') or {})
        yield httpx.Response(200, content=BODIES[url], headers={'ETag': '"one"'}, request=httpx.Request('GET', url))

    def post(self, path, key, **body):
        response = self.api.handle(apiv1.Request(
            'POST', path, body=json.dumps(body).encode(),
            headers={'Host': '127.0.0.1', 'Content-Type': 'application/json',
                     'Idempotency-Key': key, 'Authorization': 'Bearer ' + ADMIN.key_id}))
        self.assertEqual(response.status_code, 202 if path == '/v1/checks/collect' else 200, response.json())
        return response.json()

    def submit(self, key, *, requests=3, **options):
        data = self.post('/v1/checks/collect', key, collection_id=self.group, profile_id='fixture',
                         budget=dict(max_requests=requests, max_items=5, max_bytes=1024),
                         max_seconds=10, **options)
        return '/v1/jobs/' + data['job_id']

    def details(self, path, *, live=False):
        reply = get(self.api, path, key=ADMIN.key_id, query='progress=true' if live else '')
        self.assertEqual(reply.status_code, 200, reply.json())
        return reply.json()

    def pause(self, **options):
        path = self.submit('collect', **options)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(jobrunner.JobRunner(self.home).run_pending)
            deadline = time.monotonic() + 5
            while True:
                live = self.details(path, live=True)
                self.assertIn(live['state'], ('queued', 'running'), live)
                if live.get('sources_done') == 1 and live.get('active_requests') == 1:
                    break
                self.assertLess(time.monotonic(), deadline, live)
                time.sleep(.025)
            self.post(path + '/pause', 'pause')
            paused, = future.result(timeout=5)
        self.assertEqual(paused['state'], 'paused', paused)
        self.assertCountEqual(self.calls, [FIRST, SLOW])
        self.assert_private(path, paused, live)
        return path

    def assert_private(self, path, report, *snapshots):
        saved = self.wb.jobs().checkpoint(report['job_id'], 'execution')['state']
        events = get(self.api, path + '/events', key=ADMIN.key_id)
        self.assertEqual(events.status_code, 200)
        public = json.dumps([report, *snapshots, self.details(path), list(events.stream)])
        for marker in ('private-', '.invalid', '192.0.2.'):
            self.assertNotIn(marker, json.dumps(saved))
            self.assertNotIn(marker, public)
        self.assertNotIn('completed_feeds', public)
        for digest in saved.get('completed_feeds', ()):
            self.assertNotIn(digest, public)

    def test_last_request_retries_only_the_stalled_feed_and_a_new_job_reads_both(self):
        path = self.pause(want=3)
        paused = self.details(path)
        self.assertEqual((paused['requests'], paused['bytes'], paused['added']), (2, len(BODIES[FIRST]), 1))
        self.assertEqual((paused['sources_done'], paused['sources_total'], paused['budget_remaining']['requests']),
                         (1, 2, 1))

        self.post(path + '/resume', 'resume')
        resumed, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(self.calls[2:], [SLOW])
        self.assertEqual(('/v1/jobs/' + resumed['job_id'], resumed['state']), (path, 'succeeded'))
        self.assert_private(path, resumed)
        final = self.details(path)
        self.assertEqual(final['sources_reused'], 1)
        size = len(BODIES[FIRST]) + len(BODIES[SLOW])
        expected = dict(state='succeeded', requests=3, bytes=size, raw_rows=3, sources_done=2, sources_total=2,
                        added=2, collection_before=1, collection_size=3, goal_met=True, stop_reason='want_reached')
        self.assertEqual({key: final.get(key) for key in expected}, expected)
        remaining = final['budget_remaining']
        self.assertEqual((remaining['requests'], remaining['bytes'], remaining['items']), (0, 1024 - size, 3))
        self.assertLessEqual(remaining['seconds'], paused['budget_remaining']['seconds'])
        self.assertCountEqual([row[0] for row in p.collection_candidates(self.wb.conn, self.group)], [EXISTING, A, B])

        fresh = self.submit('fresh')
        self.assertNotEqual(fresh, path)
        report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(report['state'], 'succeeded', report)
        self.assertCountEqual(self.calls[3:], [FIRST, SLOW])
        new = self.details(fresh)
        self.assertNotIn('sources_reused', new)
        self.assertEqual((new['requests'], new['bytes'], new['added'], new['collection_before']), (2, size, 0, 3))
        self.assertEqual(self.details(path), final)

    def test_same_source_id_with_a_new_url_needs_a_new_read(self):
        path = self.pause(want=4, requests=4)
        self.first_url = CHANGED
        self.post(path + '/resume', 'resume')
        resumed, = jobrunner.JobRunner(self.home).run_pending()
        self.assertCountEqual(self.calls[2:], [CHANGED, SLOW])
        self.assertNotIn('sources_reused',self.details(path))
        self.assertEqual(resumed['state'], 'succeeded', resumed)
        final = self.details(path)
        self.assertEqual((final['requests'], final['added'], final['collection_size']), (4, 3, 4))

    def test_completed_cursor_needs_no_client_allocation_and_preserves_reports(self):
        plans = self.sources(None)
        saved = set()
        def collect():
            return asyncio.run(p.collect(self.wb.conn, plans, [], collection_id=self.group,
                                         quiet=True, _completed_feeds=saved))
        self.waiting.set()
        first = collect()
        self.assertEqual(len(saved),2)
        with patch.object(httpx, 'AsyncClient', side_effect=AssertionError('unexpected transport')):
            rest = collect()
        self.assertEqual(rest['sources_total'],first['sources_total'])
        self.assertEqual([r.get('resumed') for r in rest['sources']], [True,True])
        self.assertEqual((rest['budget']['requests'],rest['budget']['bytes']),(0,0))
        self.assertCountEqual(self.calls,[FIRST,SLOW])
