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

from proxy_workbench import __main__, api, apiv1, db, gui, jobrunner, jobs, proxytool as p
from tests.test_apiv1_service import ADMIN, FakeKeys
from tests.workbench_support import add_candidate, store_profile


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
