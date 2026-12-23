"""One fixed MCP run, synthetic loopback only. No worker or outbound connection."""
import asyncio
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.integrations.mcp import status as mcp_status
from proxy_workbench.proxies.checks import engine as proxytool
from tests.integrations.mcp import test_mcp_status as support
from tests.web.api.test_apiv1_service import FakeKeys
from tests.support.workbench_support import store_profile


SETTINGS = dict(allow_run=True, run_collection='approved-collection', run_profile='approved-profile',
                run_revision=1, run_id='fixture-operation')


class ApprovedRun(unittest.TestCase):
    start = support.MonitorTest.start

    def setUp(self):
        support.MonitorTest.setUp(self)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        wb = self.enterContext(proxytool.Workbench(self.home))
        self.store = wb.jobs()
        self.group = db.create_collection(wb.conn, 'Synthetic', collection_id=SETTINGS['run_collection'])
        config = proxytool.validate_targets([dict(url='https://service.invalid/fixture-only', contains='ok')],
                                           SimpleNamespace(attempts=1, timeout=1, max_bytes=1024))
        store_profile(wb.conn, SETTINGS['run_profile'], config, revision=1)
        wb.conn.commit()
        self.identity = apiv1.Principal('scope-fixture', permissions=frozenset({'jobs.submit', 'jobs.read'}),
                                        collections=(self.group,))
        self.keys = FakeKeys([self.identity])
        self.control = self.listener()
        self.enterContext(patch.object(proxytool, 'resolve_collect_sources', side_effect=AssertionError))
        self.enterContext(patch.object(proxytool, 'proxy_client', side_effect=AssertionError))

    def listener(self):
        with patch.object(api, 'LegacyKeyStore', return_value=self.keys):
            return self.start(api.make_api_server(self.home, host='127.0.0.1', port=0, execute_jobs=False))

    def monitor(self, **changes):
        settings = dict(SETTINGS, api_port=self.control.server_port)
        return mcp_status.Monitor(**dict(settings, **changes))

    def test_explicit_opt_in_and_current_permissions(self):
        monitor = self.monitor()
        self.assertEqual(mcp_status.Monitor().start_run(), {'error': 'disabled'})
        for change in (dict(allow_run=False), dict(allow_run=1), dict(run_profile='unprofiled'),
                       dict(run_collection=''), dict(run_revision=True), dict(run_id='x\ninvalid'),
                       dict(run_profile='dynamic@2')):
            with self.assertRaises(ValueError):
                self.monitor(**change)
        with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=''):
            self.assertEqual(monitor.start_run(), {'error': 'job_key_required'})
        for rights in (('jobs.read',), ('jobs.submit',)):
            self.keys.principals[self.identity.key_id] = replace(self.identity, permissions=frozenset(rights))
            self.assertEqual(monitor.start_run(), {'error': 'access_denied'})
        self.keys.principals[self.identity.key_id] = replace(self.identity, collections=('other',))
        self.assertEqual(monitor.start_run(), {'error': 'run_refused'})
        self.keys.principals[self.identity.key_id] = self.identity
        self.assertIn('error', self.monitor(run_revision=2).start_run())
        self.assertIn('error', self.monitor(run_profile='missing').start_run())
        self.assertFalse(self.store.jobs())

    def test_one_durable_job_fresh_eta_and_no_secret_fields(self):
        monitor = self.monitor()
        first = monitor.start_run()
        self.assertNotIn('error', first)
        job, = self.store.jobs()
        self.assertEqual((first['job_id'], first['state']), (job.id, 'queued'))
        self.assertEqual(first['eta']['eta_queue_reason'], 'not_running')
        self.assertEqual(first['progress']['finished'], 0)
        self.assertEqual((job.collection_id, job.profile_id, job.profile_revision),
                         (self.group, SETTINGS['run_profile'], 1))
        self.assertTrue(job.scope.filters['no_sources'])
        self.assertEqual(job.scope.filters['want'], 1)
        self.assertEqual(job.scope.budgets, dict(max_items=20, max_requests=40, max_bytes=1048576,
                                                max_seconds=30, workers=2, rate=2))
        self.assertEqual(monitor.job(job.id), first)
        self.store.pause(job.id)
        replay = monitor.start_run()
        self.assertEqual((replay['job_id'], replay['state']), (job.id, 'paused'))
        self.assertEqual(replay['eta']['eta_goal_reason'], 'paused')
        # A fresh API object has an empty in-memory replay cache.
        self.assertEqual(self.monitor(api_port=self.listener().server_port).start_run(), replay)
        self.assertEqual(self.monitor(run_profile='different').start_run(), {'error': 'run_conflict'})
        self.assertEqual(len(self.store.jobs()), 1)
        self.keys.principals[self.identity.key_id] = replace(self.identity, collections=('other',))
        denied = monitor.start_run()
        self.assertIn('error', denied)
        self.assertNotIn('job_id', denied)
        self.keys.principals[self.identity.key_id] = replace(self.identity, revoked_at=1)
        self.assertEqual(monitor.start_run(), {'error': 'access_denied'})
        for marker in ('fixture-only', 'service.invalid', self.group, SETTINGS['run_profile'],
                       SETTINGS['run_id'], self.identity.key_id, 'scope', 'target'):
            self.assertNotIn(marker, json.dumps([first, replay, denied]))

    def test_refusal_or_redirect_never_changes_body_or_address(self):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.server.calls.append(self.path)
                self.send_response(200)
                data = b'{"stream_id":"jobs","total":0,"items":[]}'
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                self.server.calls.append((self.path, self.headers['Idempotency-Key'], body))
                self.send_response(self.server.code)
                self.send_header('Location', 'https://never.invalid/private')
                self.send_header('Content-Length', '0')
                self.end_headers()

        stub = self.start(ThreadingHTTPServer(('127.0.0.1', 0), Handler))
        stub.calls = []
        monitor = self.monitor(api_port=stub.server_port)
        for code, error in ((302, 'service_unavailable'), (400, 'run_refused')):
            stub.code = code
            self.assertEqual(monitor.start_run(), {'error': error})
        self.assertEqual(len(stub.calls), 4)
        self.assertEqual(stub.calls[1], stub.calls[3])
        path, key, body = stub.calls[1]
        self.assertEqual(path, '/v1/checks/run')
        self.assertTrue(key and body['no_sources'])
        self.assertFalse({'targets', 'sources', 'collect_budget'} & body.keys())
        self.assertFalse(self.store.jobs())

    @unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP') == '1',
                         'optional MCP SDK test')
    def test_stdio_start_run_is_argument_free_and_idempotent(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        env = {k: v for k, v in os.environ.items() if k.startswith('WORKBENCH_TEST_OFFLINE_') or k == 'PYTHONPATH'}
        env['PROXY_WORKBENCH_MCP_KEY'] = self.identity.key_id
        params = StdioServerParameters(command=sys.executable, args=[
            '-B', '-m', 'proxy_workbench.mcp_status', '--api-port', str(self.control.server_port), '--allow-run',
            '--run-collection', self.group, '--run-profile', SETTINGS['run_profile'], '--run-revision', '1',
            '--run-id', SETTINGS['run_id']], env=env)

        async def run():
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    tools = {t.name: t for t in (await client.list_tools()).tools}
                    spec = tools['start_run'].model_dump(by_alias=True)
                    self.assertFalse(spec['annotations']['readOnlyHint'])
                    self.assertTrue(spec['annotations']['openWorldHint'])
                    self.assertTrue(spec['annotations']['idempotentHint'])
                    self.assertFalse(spec['inputSchema']['properties'])
                    denied = await client.call_tool('start_run', {'url': 'https://never.invalid/'})
                    self.assertTrue(denied.model_dump(by_alias=True)['isError'])
                    self.assertFalse(self.store.jobs())
                    first = await client.call_tool('start_run', {})
                    again = await client.call_tool('start_run', {})
                    self.assertEqual(first.model_dump_json(), again.model_dump_json())
                    job, = self.store.jobs()
                    self.assertIn(job.id, first.model_dump_json())
                    for marker in (self.identity.key_id, SETTINGS['run_id'], self.group, 'fixture-only'):
                        self.assertNotIn(marker, first.model_dump_json())

        asyncio.run(asyncio.wait_for(run(), 25))
