"""Local-only monitor API and opt-in official SDK stdio round trip."""
import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api
from proxy_workbench.gateway import server as gateway
from proxy_workbench.integrations.mcp import status as mcp_status
from tests.support.offline_guard import offline_network


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append((self.path, self.headers.get('Authorization'), self.headers.get('Proxy-Authorization')))
        code, data = self.server.response
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Location', 'https://untrusted.invalid/')
        self.end_headers()
        self.wfile.write(data)


class MonitorTest(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY='scope-fixture',
                                     PROXY_WORKBENCH_MCP_GATEWAY_TOKEN='local-fixture'))

    def start(self, server):
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def stub(self):
        server = self.start(ThreadingHTTPServer(('127.0.0.1', 0), Stub))
        server.calls = []
        server.response = 200, json.dumps(dict(state='ok', available=2, proxies=3, endpoint='never-forward-me',
                                                 top=[{'proxy':'never-forward-me'}])).encode()
        return server

    def test_scoped_reads_only_never_pass_names_or_keys(self):
        control, local = self.stub(), self.stub()
        view = mcp_status.Monitor(api_port=control.server_port, gateway_port=local.server_port)
        self.assertEqual(view.pool(), {'available':2, 'state':'ok'})
        self.assertEqual(view.gateway(), {'available':2, 'proxies':3})
        self.assertEqual(local.calls[0][:2], ('/status', None))
        self.assertTrue(local.calls[0][2].startswith('Basic '))
        for key in ('../jobs', '/v1/unsafe', 'a?foo', 'a/b', 'a\nName: bad', '', True):
            self.assertEqual(view.job(key), {'error':'invalid_job'})
        control.response = 200, b'{"state":"running","targets":["secret"],"checked":2,"passed":1,"bytes":-1}'
        self.assertEqual(view.job('abc_1'), dict(state='running', checked=2, passed=1))
        self.assertEqual(control.calls, [('/v1/health',None,None),
                                         ('/v1/jobs/abc_1?progress=true','Bearer scope-fixture',None)])
        control.response = 200, b'{"error":"untrusted-data"}'
        self.assertEqual(view.pool(), {'error':'invalid_response'})

    def test_resume_and_quarantine_counts_are_projected_without_job_scope(self):
        control, local = self.stub(), self.stub()
        view = mcp_status.Monitor(api_port=control.server_port, gateway_port=local.server_port)
        control.response = 200, json.dumps(dict(state='running',phase='collect',
            sources_reused=2,collect=dict(sources_total=5,sources_done=3,requests=1,completed_feeds=['canary']),
            scope='canary',quarantine_skipped=False)).encode()
        self.assertEqual(view.job('abc_1'),dict(state='running',phase='collect',
            sources_reused=2,collect=dict(sources_total=5,sources_done=3,requests=1)))
        control.response = 200, json.dumps(dict(state='partial',quarantine_skipped=2,quarantine_before_queue=1,
            quarantine_in_queue=1,stop_reason='E_PUBLIC_QUARANTINE',notes='canary')).encode()
        self.assertEqual(view.job('abc_1'),dict(state='partial',quarantine_skipped=2,quarantine_before_queue=1,
            quarantine_in_queue=1,stop_reason='E_PUBLIC_QUARANTINE'))
        local.response = 200, b'{"available":1,"quarantined":2,"scope":"canary"}'
        self.assertEqual(view.gateway(),dict(available=1,quarantined=2))

    def test_no_redirects_requests_and_aggregate_supply_are_bounded(self):
        server = self.stub()
        moment = [0]
        view = mcp_status.Monitor(api_port=server.server_port, per_minute=1, now=lambda: moment[0])
        server.response = 302, b''
        self.assertEqual(view.pool(), {'error':'service_unavailable'})
        self.assertEqual(view.pool(), {'error':'monitor_limit'})
        self.assertEqual(len(server.calls), 1)
        moment[0] = 60
        server.response = 403, b'private response'
        self.assertEqual(view.pool(), {'error':'access_denied'})
        body = b'{"state":"ok","available":1}'
        server.response = 200, body
        for size in (2, len(body)):
            observer = mcp_status.Monitor(api_port=server.server_port, max_bytes=size)
            if size == 2:
                self.assertEqual(observer.pool(), {'error':'response_limit'})
            else:
                self.assertEqual(observer.pool()['available'], 1)
                self.assertEqual(observer.pool(), {'error':'monitor_limit'})

    def test_production_handlers_in_temporary_directory(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        control = self.start(api.make_api_server(home, port=0))
        runner = gateway.Background(home, port=0, token='local-fixture')
        self.addCleanup(runner.close)
        client = mcp_status.Monitor(api_port=control.server_port, gateway_port=runner.port)
        self.assertEqual(client.pool(), {'available':0, 'state':'ok'})
        self.assertEqual(client.gateway()['available'], 0)
        self.assertEqual(client.job('missing'), {'error':'access_denied'})

    @unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP')=='1',
                         'optional MCP SDK test')
    def test_sdk_round_trip(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        control, local = self.stub(), self.stub()
        env = {k:v for k,v in os.environ.items() if k.startswith('WORKBENCH_TEST_OFFLINE_') or k=='PYTHONPATH'}
        params = StdioServerParameters(command=sys.executable, args=[
            '-m','proxy_workbench.mcp_status', '--api-port',str(control.server_port),
            '--gateway-port',str(local.server_port)], env=env)

        async def run():
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    names = {t.name for t in (await client.list_tools()).tools}
                    self.assertEqual(names, {'gateway_status', 'pool_status', 'job_status', 'job_list'})
                    result = await client.call_tool('pool_status', {})
                    payload = result.model_dump_json()
                    self.assertIn('available', payload)
                    self.assertNotIn('never-forward-me', payload)
                    self.assertEqual(len(control.calls), 1)
        asyncio.run(asyncio.wait_for(run(), 25))
