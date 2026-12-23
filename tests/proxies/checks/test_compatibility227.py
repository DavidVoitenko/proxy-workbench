"""Offline CLI recovery after a match, while source and check tasks shut down."""
import asyncio
from contextlib import asynccontextmanager
import json
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.cli import resume as cli_resume
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks import test_cli_resume_collection as fixture


class GoalRecovery(unittest.TestCase):
    def setUp(self):
        self.case = case = fixture.ResumeCollection()
        self.addCleanup(case.doCleanups)
        case.setUp()

    def saved(self, name='collection'):
        state, = self.case.conn.execute('SELECT state_json FROM checkpoint WHERE name=?', (name,)).fetchone()
        return json.loads(state)

    def interrupt_report(self, *options, wait_for=None):
        case = self.case
        atomic = p.atomic

        def stop(path, data):
            if path.name == 'sources-report.json':
                raise asyncio.CancelledError
            return atomic(path, data)

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            if url == fixture.SLOW and not wait_for:
                case.feeds.append(url)
                await asyncio.wait_for(asyncio.Future(), 3)
            async with case.feed(client, url, *args, **kwargs) as response:
                yield response

        with patch.object(p, 'atomic', stop), patch.object(p, '_source_stream', feed):
            case.cli(*options, interrupt='report', wait_for=wait_for)
        self.assertCountEqual(case.feeds, (fixture.FAST, fixture.SLOW))

    def test_goal_after_last_allowed_check_skips_unfinished_list_and_keeps_costs(self):
        case = self.case
        options = ('--check-as-collected', '--want', '1', '--collect-max-requests', '4',
                   '--max-requests', '1', '--run-max-bytes', '2')
        self.interrupt_report(*options)
        self.assertEqual(case.hits, [fixture.A])
        before = self.saved()
        self.assertEqual((before['requests'], len(before['completed_feeds'])), (2, 1))
        with patch.object(p, 'resolve_collect_sources', side_effect=AssertionError('catalog reopened')):
            result = case.cli(*options)
        self.assertEqual((case.feeds, case.hits), ([], []))
        self.assertEqual((result['requests'], result['bytes'], result['checked'], result['pending']), (1, 2, 1, 0))
        self.assertEqual((result['found'], result['stop_reason']), (1, 'want_reached'))
        self.assertEqual(self.saved(), before)
        report = json.loads((case.home / 'sources-report.json').read_bytes())
        self.assertEqual((report['budget']['requests'], report['budget']['max_requests']), (0, 2))
        self.assertEqual((report['stop_reason'], report['sources_total']), ('want_reached', 2))
        self.assertEqual(case.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 1)
        self.assertIsNone(case.conn.execute("SELECT 1 FROM checkpoint WHERE name='cli_resume'").fetchone())
        self.assertTrue((case.home / 'exports/current.json').is_file())

    def test_saved_rejection_and_spent_budget_cannot_become_a_match(self):
        case = self.case
        options = ('--check-as-collected', '--want', '1', '--max-requests', '1')
        self.interrupt_report(*options)
        case.conn.execute("UPDATE observations SET verdict=json_set(verdict,'$.check_passed',json('false'))")
        case.conn.execute("UPDATE results SET payload=json_set(payload,'$.check_passed',json('false'))")
        case.conn.commit()
        result = case.cli(*options)
        self.assertEqual((case.feeds, case.hits), ([], []))
        self.assertEqual((result['found'], result['requests'], result['stop_reason']), (0, 1, 'E_LIMIT_BUDGET'))

    def test_default_continuation_finishes_paused_batch_before_judge_setup(self):
        case = self.case
        options = ('--check-as-collected', '--want', '1', '--count-what', 'exit',
                   '--judge-url', 'https://judge.invalid/')
        main = fixture.__main__.main

        def continuation(argv):
            return main([item for item in argv if item != '--recheck'])

        with patch.object(fixture.__main__, 'main', continuation), \
                patch.object(p, 'detect_own_ips', return_value={'192.0.2.98'}) as direct, \
                patch.object(p, 'judge_proxy', return_value=dict(exit_ip='192.0.2.99', level='elite')) as judge:
            with patch.object(p, 'finish_scan_job', side_effect=asyncio.CancelledError):
                case.cli(*options, interrupt='close', wait_for=fixture.A)
            self.assertEqual(case.conn.execute('SELECT state FROM job').fetchone()[0], 'paused')
            result = case.cli(*options)
            direct.assert_awaited_once()
            judge.assert_awaited_once()
        self.assertEqual((case.feeds, case.hits), ([], []))
        self.assertEqual((result['found'], result['checked'], result['stop_reason']), (1, 1, 'want_reached'))
        self.assertEqual(case.conn.execute('SELECT state FROM job').fetchone()[0], 'succeeded')

    def test_expired_evidence_reopens_only_the_missing_source(self):
        case = self.case
        options = ('--check-as-collected', '--want', '1', '--max-requests', '2')
        self.interrupt_report(*options)
        case.conn.execute("UPDATE observations SET verdict=json_set(verdict,'$.valid_until',1)")
        case.conn.execute("UPDATE results SET payload=json_set(payload,'$.valid_until',1),valid_until=1")
        case.conn.commit()
        result = case.cli(*options)
        self.assertEqual((case.feeds, case.hits), ([fixture.SLOW], [fixture.B]))
        self.assertEqual((result['found'], result['requests'], result['checked']), (1, 2, 2))

    def test_two_batches_reconstruct_distinct_addresses_before_source_selection(self):
        case = self.case
        options = ('--check-as-collected', '--want', '2', '--count-what', 'ip', '--max-requests', '5')
        self.interrupt_report(*options, wait_for=fixture.A)
        self.assertEqual(len(self.saved('cli_resume')['batches']), 2)
        case.first = fixture.REPLACED
        result = case.cli(*options)
        self.assertEqual((case.feeds, case.hits), ([], []))
        self.assertEqual((result['found'], result['requests'], result['checked']), (2, 2, 2))

    def test_sequential_resume_keeps_original_unchecked_tail(self):
        case = self.case
        options = ('--want', '1', '--max-requests', '2')
        with patch.object(cli_resume.CollectionRun, 'finish', side_effect=asyncio.CancelledError):
            case.cli(*options, interrupt='finish')
        self.assertEqual(len(case.hits), 1)
        case.first = fixture.REPLACED
        result = case.cli(*options)
        self.assertEqual((case.feeds, case.hits), ([], []))
        self.assertEqual((result['checked'], result['pending'], result['scope_candidates']), (1, 1, 2))
        self.assertEqual((result['found'], result['stop_reason']), (1, 'want_reached'))

    def test_cancel_consumed_during_redirect_close_does_not_start_next_request(self):
        case = self.case
        closed = []

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            if url == fixture.SLOW:
                case.feeds.append(url)
                yield httpx.Response(302, headers={'Location': fixture.REPLACED}, request=httpx.Request('GET', url))
                try:
                    await asyncio.wait_for(asyncio.Future(), 2)
                except asyncio.CancelledError:
                    closed.append(url)
                return
            async with case.feed(client, url, *args, **kwargs) as response:
                yield response

        with patch.object(p, '_source_stream', feed):
            result = case.cli('--check-as-collected', '--want', '1')
        self.assertEqual(closed, [fixture.SLOW])
        self.assertCountEqual(case.feeds, [fixture.FAST, fixture.SLOW])
        self.assertEqual((result['found'], self.saved()['requests']), (1, 2))

    def test_goal_stops_list_while_another_check_is_still_in_flight(self):
        case = self.case
        case.rows[fixture.FAST] = [fixture.A, fixture.B]
        entered, closed = asyncio.Event(), asyncio.Event()
        order = []

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            if url == fixture.SLOW:
                case.feeds.append(url)
                try:
                    await asyncio.wait_for(asyncio.Future(), 3)
                finally:
                    order.append('list')
                    closed.set()
            async with case.feed(client, url, *args, **kwargs) as response:
                yield response

        def client(proxy, config):
            async def answer(request):
                case.hits.append(proxy)
                if len(case.hits) == 1:
                    await asyncio.wait_for(entered.wait(), 2)
                else:
                    entered.set()
                    await asyncio.wait_for(closed.wait(), 2)
                    order.append('reply')
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        with patch.object(p, 'proxy_client', client), patch.object(p, '_source_stream', feed):
            result = case.cli('--check-as-collected', '--want', '1', '--workers', '2')
        self.assertEqual(order, ['list', 'reply'])
        self.assertEqual((result['checked'], result['requests']), (2, 2))
