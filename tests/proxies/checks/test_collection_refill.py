"""Public entry points agree on the scope and cost of a candidate refill."""
import asyncio
from contextlib import asynccontextmanager, closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.jobs import runner as jobrunner, store as jobs
from proxy_workbench.proxies.checks import engine as p
from tests.web.api.test_apiv1_service import ADMIN, FakeKeys
from tests.support.workbench_support import add_candidate, store_profile


class CollectionRefillTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.addCleanup(os.umask, os.umask(0o077))
        self.conn = self.enterContext(closing(p.open_db(self.home / db.DB_FILENAME)))
        self.group = db.create_collection(self.conn, 'Work', collection_id='work')
        self.rows = [f'http://192.0.2.{i}:8080' for i in range(1, 8)]
        add_candidate(self.conn, self.rows[0], collection_id=self.group)
        for addr in self.rows[1:4]:
            add_candidate(self.conn, addr)
        store_profile(self.conn, 'fixture', {'targets': [{'url': 'https://service.invalid/'}]})
        self.conn.commit()
        self.inputs = self.home / 'fixture.txt'
        self.inputs.write_text('\n'.join(self.rows) + '\n', encoding='utf-8')
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected network')))
        self.enterContext(patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')))
        self.calls = []
        self.client = apiv1.ApiV1(api.WorkbenchService(self.home), FakeKeys([ADMIN]))

    def run_collect(self, *args):
        progress = self.home / 'progress.json'
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(io.StringIO()):
            code = __main__.main(['collect', '--collection', self.group, '--data', str(self.home),
                                  '--progress-file', str(progress), '--json', *args])
        self.assertEqual(code, 0)
        report = json.loads(output.getvalue())
        saved = json.loads((self.home / 'sources-report.json').read_bytes())
        self.assertEqual(report, {key: saved[key] for key in report})
        self.assertEqual(report['collection_id'], self.group)
        self.assertEqual(report['collection_size'], len(db.collection_members(self.conn, self.group)))
        self.assertEqual(report['collection_size'], json.loads(progress.read_bytes())['candidates'])
        return report

    def post(self, operation, key, **options):
        return self.client.handle(apiv1.Request(
            'POST', '/v1/checks/' + operation,
            headers={'Host': '127.0.0.1', 'Authorization': 'Bearer ' + ADMIN.key_id,
                     'Content-Type': 'application/json', 'Idempotency-Key': key},
            body=json.dumps(dict(collection_id=self.group, profile_id='fixture', **options)).encode()))

    def test_limit_counts_new_members_and_satisfied_goal_skips_resolution(self):
        flags = ('--no-sources', '--input', str(self.inputs), '--allow-private-endpoints')
        result = self.run_collect(*flags, '--want', '5', '--max-items', '2')
        self.assertEqual((result['collection_before'], result['added'], result['collection_size']), (1, 2, 3))
        self.assertEqual((result['goal_met'], result['stop_reason']), (False, 'want_short_endpoint'))
        result = self.run_collect(*flags, '--want', '5')
        self.assertEqual((result['added'], result['goal_met']), (2, True))
        with patch.object(p, 'resolve_collect_sources', side_effect=AssertionError('unneeded lookup')):
            result = self.run_collect('--want', '5', '--input', str(self.home / 'absent'))
        self.assertEqual((result['added'], result['budget']['bytes'], result['sources_total']), (0, 0, 0))
        self.assertEqual(len(db.collection_members(self.conn, db.PUBLIC_COLLECTION_ID)), 3)

    def test_local_shortfall_only_spends_the_remaining_budget_on_the_source(self):
        body = (self.rows[1] + '\n').encode()
        self.inputs.write_bytes(body)
        remote = (self.rows[2] + '\n').encode()

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            self.calls.append(url)
            yield httpx.Response(200, content=remote, request=httpx.Request('GET', url))

        def resolve(*args, **kwargs):
            # Local rows are committed before the fallback is even resolved.
            self.assertEqual(len(db.collection_members(self.conn, self.group)), 2)
            return ['https://source.invalid/list']

        with patch.object(p, '_source_stream', feed), patch.object(p, 'resolve_collect_sources', resolve), \
                patch.object(p, 'normalize', p.normalize_custom):
            report = self.run_collect('--input', str(self.inputs), '--want', '3', '--allow-private-endpoints',
                                      '--collect-max-requests', '1', '--collect-max-bytes', str(len(body + remote)))
        self.assertEqual(self.calls, ['https://source.invalid/list'])
        self.assertEqual((report['goal_met'], report['added'], report['sources_total']), (True, 2, 1))
        self.assertEqual((report['budget']['requests'], report['budget']['bytes']), (1, len(body + remote)))
        self.assertCountEqual([row[0] for row in p.collection_candidates(self.conn, self.group)], self.rows[:3])

    def test_protocol_expansion_stops_on_the_last_free_slot(self):
        body = b'192.0.2.17:8111\r\n'
        self.inputs.write_bytes(body + b'\xff\n')
        with patch.object(p, 'resolve_collect_sources', side_effect=AssertionError('unexpected resolution')):
            result = self.run_collect('--input', str(self.inputs), '--want', '3', '--detect-protocols',
                                      '--allow-private-endpoints')
        self.assertEqual((result['raw_rows'], result['added'], result['budget']['bytes']), (1, 2, len(body)))
        self.assertFalse(result['budget_exhausted'])
        self.assertCountEqual([row[0] for row in p.collection_candidates(self.conn, self.group)],
                              [self.rows[0], 'http://192.0.2.17:8111', 'socks4://192.0.2.17:8111'])

    def test_known_prefix_keeps_batched_reads_and_stops_before_touching_later_members(self):
        known = [f'http://192.0.2.9:{10000+i}' for i in range(1000)]
        self.inputs.write_text('\n'.join(known), encoding='utf-8')
        self.run_collect('--input', str(self.inputs), '--no-sources', '--allow-private-endpoints')
        last = known.pop()

        def seen_at():
            return self.conn.execute("SELECT last_seen_at FROM membership_source WHERE "
                                     "collection_id=? AND endpoint_id=? AND source_id='local'",
                                     (self.group, db.endpoint_id(last))).fetchone()[0]

        before = seen_at()
        prefix = ('\n'.join(known + [self.rows[4]]) + '\n').encode()
        self.inputs.write_bytes(prefix + f'invalid\n{last}\n{self.rows[5]}\n'.encode())
        reads = []
        original = p.open_db

        def opened(*args, **kwargs):
            conn = original(*args, **kwargs)
            conn.set_trace_callback(lambda q: reads.append(1) if 'endpoint_id FROM membership WHERE' in q else None)
            return conn

        with patch.object(p, 'open_db', opened), patch.object(p, 'resolve_collect_sources',
                                                             side_effect=AssertionError('unneeded sources')):
            result = self.run_collect('--input', str(self.inputs), '--want', '1002', '--allow-private-endpoints')
        self.assertEqual((result['raw_rows'], result['added'], result['budget']['bytes']), (1000, 1, len(prefix)))
        self.assertEqual(seen_at(), before)
        self.assertTrue(result['goal_met'])
        self.assertLess(len(reads), 16)

    def test_collect_shares_request_and_input_limits_between_sources(self):
        @asynccontextmanager
        async def stream(client, url, *args, **kwargs):
            self.calls.append(url)
            await asyncio.sleep(0)
            yield httpx.Response(200, content=(self.rows[int(url[-1])] + '\n').encode(),
                                 request=httpx.Request('GET', url))
        feeds = [f'https://unit.invalid/hidden-{n}' for n in range(1, 6)]
        with patch.object(p, '_source_stream', stream), patch.object(p, 'normalize', p.normalize_custom), \
                patch.object(p, 'resolve_collect_sources', return_value=feeds):
            result = self.run_collect('--max-requests', '2', '--collect-max-requests', '4')
        self.assertEqual((len(self.calls), result['budget']['requests'], result['added']), (2, 2, 2))
        self.assertNotIn('hidden-', json.dumps(result))
        result = self.run_collect('--input', str(self.inputs), '--no-sources', '--run-max-bytes', '7',
                                  '--allow-private-endpoints')
        self.assertLessEqual(result['budget']['bytes'], 7)
        self.assertIn('SOURCE_BYTE_BUDGET', result['budget']['exhausted'])

    def test_api_already_full_does_not_open_any_sources(self):
        response = self.post('collect', 'enough', want=1)
        self.assertEqual(response.status_code, 202, response.json())
        with patch.object(p, 'resolve_collect_sources', side_effect=AssertionError('unneeded feed')):
            report, = jobrunner.JobRunner(self.home).run_pending()
        self.assertEqual(report['state'], 'succeeded')
        result = report['result']
        self.assertEqual((result['added'], result['collection_size'], result['requests'], result['bytes']),
                         (0, 1, 0, 0))
        self.assertEqual(result['stop_reason'], 'want_reached')
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM source_observation').fetchone()[0], 0)

    def test_api_collect_honors_edited_local_rules_without_spending_a_refill_slot(self):
        response = self.post('collect', 'denylist', want=2)
        self.assertEqual(response.status_code, 202, response.json())
        (self.home / 'denylist.txt').write_text('192.0.2.2/31\n', encoding='utf-8-sig')

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            self.calls.append(url)
            body = ('\n'.join(self.rows[1:4]) + '\n').encode()
            yield httpx.Response(200, content=body, request=httpx.Request('GET', url))

        with patch.object(p, '_source_stream', feed), patch.object(p, 'normalize', p.normalize_custom), \
                patch.object(p, 'resolve_collect_sources', return_value=['https://fixture.invalid/list']):
            report, = jobrunner.JobRunner(self.home).run_pending()
        result = report['result']
        self.assertEqual((report['state'], result['blocked'], result['added']), ('succeeded', 2, 1))
        self.assertEqual(result['requests'], 1)
        self.assertCountEqual([row[0] for row in p.collection_candidates(self.conn, self.group)],
                              [self.rows[0], self.rows[3]])

    def test_run_uses_the_countries_just_collected_and_separate_budgets(self):
        hits = []

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            self.calls.append(url)
            body = [{'ip': f'192.0.2.{i}', 'port': 8080, 'protocols': ['http'], 'country': country}
                    for i, country in ((4, 'FR'), (5, 'DE'), (6, 'DE'))]
            yield httpx.Response(200, json=dict(page=1, total=3, data=body), request=httpx.Request('GET', url))

        def client(proxy, config):
            def answer(request):
                hits.append(proxy)
                return httpx.Response(200, content=b'ok')
            return httpx.AsyncClient(transport=httpx.MockTransport(answer), trust_env=False)

        plans = [p.SourcePlan('fixture', 'https://source.invalid/list', 'geonode')]
        with patch.object(p, '_source_stream', feed), patch.object(p, 'proxy_client', client), \
                patch.object(p, 'resolve_collect_sources', return_value=plans), \
                patch.object(p, 'normalize', p.normalize_custom), redirect_stdout(io.StringIO()), \
                redirect_stderr(io.StringIO()):
            code = __main__.main(['run', '--data', str(self.home), '--collection', self.group,
                                  '--url', 'https://service.invalid/health', '--country', 'DE',
                                  '--attempts', '1', '--workers', '1', '--rate', '0', '--prefilter', '0',
                                  '--collect-max-requests', '1', '--max-requests', '2'])
        self.assertEqual(code, 0)
        self.assertEqual(len(self.calls), 1)
        self.assertCountEqual(hits, self.rows[4:6])
        report = json.loads((self.home / 'sources-report.json').read_bytes())
        self.assertEqual((report['collection_id'], report['added'], report['budget']['requests']),
                         (self.group, 3, 1))

    def test_archived_scope_cannot_queue_collect_or_check(self):
        db.archive_collection(self.conn, self.group)
        for operation in ('collect', 'check', 'recheck'):
            self.assertEqual(self.post(operation, operation).status_code, 404)
        self.assertEqual(jobs.JobStore(self.conn).jobs(), [])

    def test_desktop_passes_selected_collection_to_the_collector(self):
        app = gui.App(self.home)
        self.addCleanup(app.close)
        settings = dict(gui.defaults(), collection=self.group, sources=[], use_sources=False,
                        proxies='192.0.2.1:8080')
        with patch.object(gui.subprocess, 'Popen') as launch:
            launch.return_value.poll.return_value = None
            launch.return_value.wait.return_value = 0
            app.start(dict(action='collect', settings=settings))
        command = launch.call_args.args[0]
        self.assertEqual(command[command.index('--collection') + 1], self.group)
        self.assertIn('--no-sources', command)
