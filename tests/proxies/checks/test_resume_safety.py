"""CLI stop races while local input is still being published."""
import asyncio
from contextlib import asynccontextmanager
import json
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as proxytool
from tests.proxies.checks import test_cli_resume_collection as fixture
from tests.support.offline_guard import offline_network


class ResumeSafety(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.case = fixture.ResumeCollection()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def local_inputs(self):
        case = self.case
        first = case.home / 'first.txt'
        last = case.home / 'last.txt'
        first.write_text(fixture.A + '\n')
        # The local reader yields every 1024 lines. Leave time for the
        # first check to finish while no remote reader exists yet.
        last.write_text('#\n' * (128 * 1024) + fixture.A + '\n' + fixture.C + '\n')
        return first, last

    def local_stop(self, *options, reason):
        case = self.case
        first, last = self.local_inputs()
        report = case.cli('--check-as-collected', '--allow-private-endpoints',
                          '--input', str(first), '--input', str(last), *options)
        self.assertEqual(case.hits, [fixture.A])
        self.assertEqual(case.feeds, [])
        self.assertEqual((report['checked'], report['requests'], report['bytes']), (1, 1, 2))
        self.assertEqual((report['scope_candidates'], report['pending'], report['stop_reason']), (2, 1, reason))
        sources = json.loads((case.home / 'sources-report.json').read_bytes())
        self.assertEqual((sources['budget']['requests'], sources['added'], sources['sources_total']), (0, 2, 2))
        self.assertEqual((sources['stopped_early'], sources['stop_reason']), (True, reason))
        self.assertEqual(sources['budget']['bytes'], first.stat().st_size + last.stat().st_size)
        self.assertEqual(case.conn.execute('SELECT count(*) FROM source_observation').fetchone()[0], 0)
        self.assertCountEqual([row[0] for row in proxytool.collection_candidates(case.conn, db.PUBLIC_COLLECTION_ID)],
                              [fixture.A, fixture.C])
        self.assertEqual(case.conn.execute('SELECT count(*) FROM job').fetchone()[0], 1)
        self.assertFalse(case.conn.execute("SELECT 1 FROM checkpoint WHERE name='cli_resume'").fetchone())

    def test_goal_before_remote_tasks_exist_does_not_open_any_list(self):
        self.local_stop('--want', '1', '--cancel-on-goal', reason='want_reached')

    def test_request_limit_before_remote_tasks_exist_keeps_the_last_local_batch(self):
        self.local_stop('--max-requests', '1', reason='E_LIMIT_BUDGET')

    def test_byte_limit_before_remote_tasks_exist_stops_source_admission(self):
        self.local_stop('--run-max-bytes', '2', reason='E_LIMIT_BUDGET')

    def test_local_checks_still_admit_feeds_when_the_goal_needs_another_member(self):
        case = self.case
        first, last = self.local_inputs()
        report = case.cli('--check-as-collected', '--allow-private-endpoints', '--want', '3',
                          '--input', str(first), '--input', str(last))
        self.assertCountEqual(case.feeds, [fixture.FAST, fixture.SLOW])
        self.assertCountEqual(case.hits, [fixture.A, fixture.B, fixture.C])
        self.assertEqual((report['found'], report['pending'], report['stop_reason']), (3, 0, 'want_reached'))

    def test_last_remote_commit_during_final_probe_counts_matching_new_members_once(self):
        case = self.case
        case.rows[fixture.SLOW] = [fixture.A, fixture.B, fixture.B, fixture.C.replace('http:', 'socks5:')]
        delivered = asyncio.Event()

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            async with case.feed(client, url, *args, **kwargs) as response:
                yield response
            if url == fixture.SLOW:
                delivered.set()

        def client(proxy, config):
            async def answer(request):
                case.hits.append(proxy)
                case.inflight.set()
                await asyncio.wait_for(delivered.wait(), 2)
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        with patch.object(proxytool, '_source_stream', feed), patch.object(proxytool, 'proxy_client', client):
            report = case.cli('--check-as-collected', '--protocol', 'http', '--max-requests', '1',
                              wait_for=fixture.A)
        self.assertEqual(case.hits, [fixture.A])
        self.assertCountEqual(case.feeds, [fixture.FAST, fixture.SLOW])
        self.assertEqual((report['scope_candidates'], report['checked'], report['pending']), (2, 1, 1))
        self.assertEqual(report['stop_reason'], 'E_LIMIT_BUDGET')
        self.assertEqual(case.conn.execute('SELECT count(*) FROM membership').fetchone()[0], 3)
        self.assertEqual(case.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 1)
