"""A read-only service snapshot over loopback HTTP and real MCP stdio."""
import asyncio
from contextlib import closing
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.integrations.mcp import status as mcp_status
from tests.integrations.mcp import test_mcp_status as support


class QueueMonitor(unittest.TestCase):
    setUp = support.MonitorTest.setUp
    start = support.MonitorTest.start
    stub = support.MonitorTest.stub

    def test_is_opt_in_and_does_not_expose_an_old_running_estimate(self):
        control = self.stub()
        view = mcp_status.Monitor(api_port=control.server_port)
        self.assertEqual(view.queue(), {'error': 'disabled'})
        self.assertEqual(control.calls, [])
        view = mcp_status.Monitor(api_port=control.server_port, queue_status=True)
        for key in ('', 'header\r\nmore', 'token with spaces'):
            with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=key):
                self.assertEqual(view.queue(), {'error': 'job_key_required'})
        self.assertEqual(control.calls, [])
        control.response = 200, b'{"depth":4,"capacity":3,"running":4,"secret":"omit"}'
        self.assertEqual(view.queue(), dict(depth=4, capacity=3, full=True, breakdown=False))
        self.assertEqual(control.calls, [('/v1/queue', 'Bearer scope-fixture', None)])

    def test_aggregate_shape_denials_and_limits(self):
        control = self.stub()
        view = mcp_status.Monitor(api_port=control.server_port, queue_status=True)
        valid = dict(queued=0, running=1, paused=3, depth=4, capacity=4)
        control.response = 200, json.dumps(dict(valid, ids=['private-id'], profile='secret')).encode()
        self.assertEqual(view.queue(), dict(valid, full=True, breakdown=True))
        for change in (dict(queued=True), dict(running=-1), dict(capacity=0), dict(depth=2),
                       dict(queued=2**53), dict(paused=None), dict(running='1'), dict(running=1.0)):
            control.response = 200, json.dumps(dict(valid, **change)).encode()
            self.assertEqual(view.queue(), {'error': 'invalid_response'})
        for bad in (b'{"depth":0,"depth":3,"capacity":3}', b'{"depth":1,"capacity":2,"paused":1}'):
            control.response = 200, bad
            self.assertEqual(view.queue(), {'error': 'invalid_response'})
        for status, error in ((403, 'access_denied'), (429, 'service_limit'), (503, 'service_unavailable')):
            control.response = status, b'{"error":"private text"}'
            self.assertEqual(view.queue(), {'error': error})
        control.response = 200, json.dumps(valid).encode()
        tight = mcp_status.Monitor(api_port=control.server_port, queue_status=True, max_bytes=8, per_minute=1)
        self.assertEqual(tight.queue(), {'error': 'response_limit'})
        self.assertEqual(tight.queue(), {'error': 'monitor_limit'})

    def test_saved_service_delay_only_for_a_partial_job(self):
        control = self.stub()
        view = mcp_status.Monitor(api_port=control.server_port)
        for code in (429, 502, 503, 504):
            safe = dict(state='partial', stop_reason='RATE_LIMITED' if code == 429 else 'TARGET_UNAVAILABLE',
                        target_status=code, next_attempt_at=1900000000.5)
            control.response = 200, json.dumps(dict(safe, target_index=3, url='private', error_detail='omit')).encode()
            self.assertEqual(view.job('job-1'), safe)
            control.response = 200, json.dumps(dict(safe, state='paused')).encode()
            self.assertEqual(view.job('job-1'), {'state': 'paused'})
        control.response = 200, json.dumps(dict(safe, next_attempt_at='secret', target_status=True)).encode()
        self.assertEqual(view.job('job-1'), dict(state='partial', stop_reason='TARGET_UNAVAILABLE'))

    def production(self, permissions):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        db.migrate(home)
        store = jobs.JobStore(self.enterContext(closing(db.connect(home))))
        a, b, _ = [store.submit('check', jobs.Scope('group', 'profile', 1)) for n in range(3)]
        store.start(b.id)
        store.pause(b.id)
        store.start(a.id)
        manager = api.key_manager(home)
        self.addCleanup(manager.conn.close)
        reader = manager.bootstrap_admin(local_trusted=True, name='fixture', permissions=permissions)
        control = self.start(api.make_api_server(home, port=0))
        return control.server_port, reader.secret

    def test_read_status_permission_is_independent_of_jobs_read(self):
        for permissions in (('jobs.read',), ('read.status',)):
            port, token = self.production(permissions)
            view = mcp_status.Monitor(api_port=port, queue_status=True)
            with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=token):
                if permissions == ('jobs.read',):
                    self.assertEqual(view.queue(), {'error': 'access_denied'})
                else:
                    self.assertEqual(view.queue(), dict(depth=3, queued=1, paused=1, running=1,
                                                        capacity=100, full=False, breakdown=True))
                    self.assertEqual(view.jobs(), {'error': 'access_denied'})

    @unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP') == '1',
                         'optional MCP SDK test')
    def test_queue_stdio_reports_real_counts_without_job_identifiers(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        port, token = self.production(('read.status',))
        env = {k: v for k, v in os.environ.items() if k.startswith('WORKBENCH_TEST_OFFLINE_') or k == 'PYTHONPATH'}
        env['PROXY_WORKBENCH_MCP_KEY'] = token
        params = StdioServerParameters(command=sys.executable, args=[
            '-B', '-m', 'proxy_workbench.mcp_status', '--api-port', str(port), '--queue-status'], env=env)

        async def run():
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    tools = {t.name: t for t in (await client.list_tools()).tools}
                    spec = tools['queue_status'].model_dump(by_alias=True)
                    self.assertTrue(spec['annotations']['readOnlyHint'])
                    self.assertFalse(spec['annotations']['destructiveHint'])
                    self.assertFalse(spec['inputSchema'].get('properties'))
                    reply = await client.call_tool('queue_status', {})
                    payload = reply.model_dump(by_alias=True)
                    self.assertFalse(payload['isError'])
                    self.assertNotIn(token, reply.model_dump_json())
                    self.assertEqual(json.loads(payload['content'][0]['text']),
                                     dict(depth=3, capacity=100, full=False, queued=1,
                                          paused=1, running=1, breakdown=True))

        asyncio.run(asyncio.wait_for(run(), 25))
