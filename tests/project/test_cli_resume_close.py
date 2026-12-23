"""CLI shutdown after EOF must still persist a completed source."""
import asyncio
from contextlib import asynccontextmanager
import json
import unittest
from unittest.mock import patch

import httpx

from tests.proxies.checks import test_cli_resume_collection as fixture


class ResumeAfterEOF(unittest.TestCase):
    def setUp(self):
        self.case = fixture.ResumeCollection()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()

    def saved(self):
        return json.loads(self.case.conn.execute(
            "SELECT state_json FROM checkpoint WHERE name='collection'").fetchone()[0])

    @asynccontextmanager
    async def close_after_check(self, client, url, *args, **kwargs):
        case = self.case
        if url == fixture.FAST:
            async with case.feed(client, url, *args, **kwargs) as response:
                yield response
            return
        case.feeds.append(url)
        await asyncio.wait_for(case.inflight.wait(), 3)
        yield httpx.Response(200, content=self.body, request=httpx.Request('GET', url))
        # EOF already reached. Only the response's async cleanup remains.
        case.stop.touch()
        await asyncio.wait_for(asyncio.Future(), 3)

    def resume(self, *, kind='http', spare=False):
        case = self.case
        plans = case.sources()
        plans[1].kind = kind
        if kind == 'json-records':
            plans[1].profile = dict(kind=kind, profile='generic-v1', config={})
        cost = len(fixture.A) + 1 + len(self.body)
        options = ('--check-as-collected', '--collect-max-requests', '3' if spare else '2',
                   '--collect-max-bytes', str(cost * 2 if spare else cost), '--collect-max-items', '4',
                   '--max-requests', '3')
        with patch.object(fixture.p, 'resolve_collect_sources', return_value=plans):
            with patch.object(fixture.p, '_source_stream', self.close_after_check):
                case.cli(*options, wait_for=fixture.A, interrupt='collect')
            self.assertEqual((case.feeds, case.hits), ([fixture.FAST, fixture.SLOW], [fixture.A]))
            result = case.cli(*options)
        self.assertEqual(case.feeds, [])
        self.assertEqual(case.hits, [fixture.B, fixture.C])
        self.assertEqual((result['requests'], result['checked'], result['pending']), (3, 3, 0))
        state = self.saved()
        self.assertEqual((state['requests'], state['bytes'], state['added']), (2, cost, 3))
        self.assertEqual((len(state['completed_feeds']), state['sources_reused']), (2, 2))

    def test_exact_budget_preserves_unqueued_addresses_in_canonical_order(self):
        self.body = '\n'.join((fixture.C, fixture.A, fixture.B, fixture.C)).encode()
        self.resume()

    def test_spare_budget_does_not_redownload_completed_document(self):
        self.body = json.dumps([dict(ip=f'192.0.2.{i}', port=8080, protocol='http') for i in (3, 2)]).encode()
        self.resume(kind='json-records', spare=True)

    def test_check_budget_counts_the_tail_arriving_during_shutdown(self):
        case = self.case
        self.body = '\n'.join((fixture.C, fixture.B)).encode()
        options = ('--check-as-collected', '--collect-max-requests', '2', '--max-requests', '2')
        with patch.object(fixture.p, '_source_stream', self.close_after_check):
            case.cli(*options, wait_for=fixture.A, interrupt='collect')
        result = case.cli(*options)
        self.assertEqual((case.feeds, case.hits), ([], [fixture.B]))
        self.assertEqual((result['requests'], result['checked'], result['pending']), (2, 2, 1))
        self.assertEqual(result['stop_reason'], 'E_LIMIT_BUDGET')

    def test_first_page_commits_but_does_not_finish_a_paginated_source(self):
        case = self.case
        plans = case.sources()
        plans[1].kind = 'geonode'
        self.body = json.dumps(dict(page=1, total=2, data=[
            dict(ip='192.0.2.2', port=8080, protocols=['http'])])).encode()
        options = ('--check-as-collected', '--collect-max-requests', '3')
        with patch.object(fixture.p, 'resolve_collect_sources', return_value=plans), \
                patch.object(fixture.p, '_source_stream', self.close_after_check):
            case.cli(*options, wait_for=fixture.A, interrupt='collect')
        state = self.saved()
        self.assertEqual(len(case.feeds), 2)
        self.assertEqual((state['added'], len(state['completed_feeds'])), (2, 1))
        self.assertEqual((state['requests'], state['bytes']), (2, len(fixture.A) + 1 + len(self.body)))

    def test_connection_error_during_close_keeps_completed_list_while_check_is_stopped(self):
        case = self.case
        options = ('--check-as-collected', '--collect-max-requests', '2', '--max-requests', '3')

        @asynccontextmanager
        async def broken_close(client, url, *args, **kwargs):
            async with case.feed(client, url, *args, **kwargs) as response:
                yield response
            if url == fixture.SLOW:
                raise httpx.CloseError('disconnected after EOF')

        with patch.object(fixture.p, '_source_stream', broken_close):
            case.cli(*options, wait_for=fixture.A, interrupt=fixture.A)
        result = case.cli(*options)
        self.assertEqual((case.feeds, case.hits), ([], [fixture.A, fixture.B]))
        self.assertEqual((result['requests'], result['checked'], result['pending']), (3, 2, 0))
        self.assertEqual(len(self.saved()['completed_feeds']), 2)
