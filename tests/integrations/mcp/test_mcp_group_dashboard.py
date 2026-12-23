"""Opt-in local group dashboard over the real HTTP listener and MCP stdio."""
import asyncio
from copy import deepcopy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.gateway import group_metrics as gm, group_metrics_http as http, group_ports
from proxy_workbench.integrations.mcp import status as mcp
from tests.support.offline_guard import offline_network
from tests.gateway.test_group_metrics import IDS, config, group


KEY = 'synthetic-only-token'


class Stub(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append((self.path, self.headers.get('Host'), self.headers.get('Authorization'),
                                  self.headers.get('Proxy-Authorization')))
        code, raw, extra = self.server.response
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(raw)))
        for key, value in extra.items():
            self.send_header(key, value)
        self.end_headers()
        if self.server.drip:
            try:
                for byte in raw:
                    self.wfile.write(bytes([byte]))
                    time.sleep(.02)
            except OSError:
                pass
        else:
            self.wfile.write(raw)


class DashboardTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.home / group_ports.CONFIG
        self.path.write_text(json.dumps(config(
            group('settled', 8901, limit_bytes=512, used_bytes=100),
            group('held', 8902, limit_bytes=1234, used_bytes=20),
            group('unlimited', 8903, selection=None),
            reserved=[IDS['held']])))
        self.checked = int(time.time()) - 10
        self.ready, self.held, self.unknown = [gm.pseudonym(IDS[k]) for k in ('settled', 'held', 'unlimited')]
        self.working = self.home / 'fixture.json'
        self.working.write_text(json.dumps(dict(schema=1, groups={
            self.ready: dict(working=1, checked_at=self.checked),
            self.held: dict(working=0, checked_at=self.checked)})))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=KEY,
                                     PROXY_WORKBENCH_MCP_GATEWAY_TOKEN=KEY,
                                     HTTP_PROXY='http://127.0.0.1:1', NO_PROXY=''))

    def start(self):
        return self.enterContext(http.GroupMetricsServer(self.home, working_path=self.working, max_age=60))

    def stub(self, **options):
        server = ThreadingHTTPServer(('127.0.0.1', 0), Stub)
        server.calls = []
        server.drip = False
        worker = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(worker.join, 2)
        self.addCleanup(server.shutdown)
        return server, mcp.Monitor(group_metrics_port=server.server_port, **options)

    def private(self, text):
        for marker in (KEY, *IDS.values(), 'private.example.test', 'Germany secret', 'vip-tag',
                       'pool-private', '192.0.2.', 'http://', '127.0.0.1', str(self.home)):
            self.assertNotIn(marker, text)

    def test_requires_an_explicit_distinct_port(self):
        self.assertEqual(mcp.Monitor().group_dashboard(), {'error': 'disabled'})
        for value in (0, 1, 1023, 65536, 8765, 8899, True, '1122', 8899.0, []):
            with self.assertRaises(ValueError):
                mcp.Monitor(group_metrics_port=value)

    def test_real_listener_preserves_measured_zero_unknown_and_reserved_balances(self):
        server = self.start()
        monitor = mcp.Monitor(group_metrics_port=server.port)
        result = monitor.group_dashboard()
        self.private(json.dumps(result))
        self.assertEqual(set(result), {'snapshot', 'working_source', 'configured', 'groups'})
        self.assertEqual((result['snapshot'], result['configured'], result['working_source']), ('ok', 3, 'file'))
        rows = result['groups']
        self.assertEqual((rows[self.ready]['working'], rows[self.ready]['remaining_bytes']), (1, 412))
        self.assertEqual((rows[self.held]['working'], rows[self.held]['state']), (0, 'down'))
        self.assertEqual(rows[self.held]['used_bytes_lower_bound'], 20)
        self.assertIsNone(rows[self.held]['remaining_bytes'])
        self.assertIsNone(rows[self.held]['used_bytes'])
        self.assertIsNone(rows[self.unknown]['working'])
        self.assertIsNone(rows[self.unknown]['assigned'])
        self.assertNotIn('working_checked_at', rows[self.ready])
        self.working.write_text('broken')
        self.assertIsNone(monitor.group_dashboard()['groups'][self.ready]['working'])
        self.path.write_text('broken')
        self.assertEqual(monitor.group_dashboard(), {'error': 'service_unavailable'})

    def test_fixed_request_never_sends_other_credentials_or_follows_redirects(self):
        server, monitor = self.stub(per_minute=2)
        server.response = 302, b'', {'Location': 'http://127.0.0.1:1/' + KEY}
        self.assertEqual(monitor.group_dashboard(), {'error': 'service_unavailable'})
        server.response = 200, b'{}', {}
        self.assertEqual(monitor.group_dashboard(), {'error': 'invalid_response'})
        self.assertEqual(monitor.group_dashboard(), {'error': 'monitor_limit'})
        self.assertEqual(server.calls, [('/group-dashboard.json', f'127.0.0.1:{server.server_port}', None, None)] * 2)
        tight = mcp.Monitor(group_metrics_port=server.server_port, max_bytes=1)
        self.assertEqual(tight.group_dashboard(), {'error': 'response_limit'})

    def test_shape_and_counter_conflicts_are_rejected_without_echo(self):
        server, monitor = self.stub()
        valid = self.start()._provider.get()
        for change in (dict(schema=True), dict(working_source=KEY), dict(snapshot=KEY), dict(configured=9),
                       dict(configured=True), dict(groups={KEY: {}}), dict(secret=KEY),
                       dict(groups={KEY: {}, 'a': {}, 'b': {}})):
            server.response = 200, json.dumps(dict(valid, **change)).encode(), {}
            self.assertEqual(monitor.group_dashboard(), {'error': 'invalid_response'})
        for change in (dict(state=KEY), dict(assigned=True), dict(working=-1), dict(working=2),
                       dict(working_age_seconds=500), dict(working_checked_at=KEY), dict(remaining_bytes=999),
                       dict(used_bytes_lower_bound=99), dict(used_bytes=1.5), dict(target=KEY), dict(period=KEY)):
            data = deepcopy(valid)
            data['groups'][self.ready].update(change)
            server.response = 200, json.dumps(data).encode(), {}
            self.assertEqual(monitor.group_dashboard(), {'error': 'invalid_response'})
        raw = json.dumps(valid).encode()
        for payload, extra in ((raw.replace(b'{', b'{"schema":1,', 1), {}), (b'not-json', {}),
                               (raw, {'Content-Encoding': 'gzip'}), (raw, {'Transfer-Encoding': 'chunked'}),
                               (raw, {'Content-Length': str(len(raw))})):
            server.response = 200, payload, extra
            error = 'response_limit' if 'Content-Length' in extra else 'invalid_response'
            self.assertEqual(monitor.group_dashboard(), {'error': error})

    def test_budget_only_and_absent_snapshots(self):
        server = self.enterContext(http.GroupMetricsServer(self.home))
        monitor = mcp.Monitor(group_metrics_port=server.port)
        board = monitor.group_dashboard()
        self.assertEqual(board['working_source'], 'none')
        self.assertTrue(all(row['working'] is None for row in board['groups'].values()))
        self.path.unlink()
        self.assertEqual(monitor.group_dashboard(),
                         dict(snapshot='absent', configured=0, working_source='none', groups={}))

    def test_expired_readings_are_removed_even_inside_an_otherwise_recent_snapshot(self):
        server, monitor = self.stub()
        board = self.start()._provider.get()
        generated = board['generated_at']
        for name in (self.ready, self.held):
            board['groups'][name].update(working_checked_at=generated - 60, working_age_seconds=60)
        server.response = 200, json.dumps(board).encode(), {}
        with patch.object(mcp.time, 'time', return_value=generated + 1):
            rows = monitor.group_dashboard()['groups']
            self.assertIsNone(rows[self.ready]['working'])
            self.assertIsNone(rows[self.held]['working'])
            self.assertEqual((rows[self.ready]['state'], rows[self.held]['state']), ('metered', 'reserved'))
        with patch.object(mcp.time, 'time', return_value=generated + 30):
            self.assertEqual(monitor.group_dashboard(), {'error': 'stale_response'})

    def test_total_deadline_even_while_body_arrives(self):
        server, monitor = self.stub()
        server.response = 200, b' ' * 150, {}
        server.drip = True
        with patch.object(mcp, '_DASHBOARD_TIMEOUT', .15):
            start = time.monotonic()
            self.assertIn('error', monitor.group_dashboard())
            self.assertLess(time.monotonic() - start, 1.5)
            with monitor._lock:
                self.assertEqual(monitor.group_dashboard(), {'error': 'unavailable'})
            self.assertEqual(len(server.calls), 1)

    @unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP') == '1',
                         'optional MCP SDK test')
    def test_real_stdio_exposes_one_extra_read_only_tool_without_arguments(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        server = self.start()
        env = {k: v for k, v in os.environ.items() if k.startswith('WORKBENCH_TEST_OFFLINE_') or k == 'PYTHONPATH'}
        params = StdioServerParameters(command=sys.executable,
                                       args=['-B', '-m', 'proxy_workbench.mcp_status',
                                             '--group-metrics-port', str(server.port)], env=env)

        async def run():
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    tools = {t.name: t for t in (await client.list_tools()).tools}
                    self.assertEqual(set(tools), {'pool_status', 'gateway_status', 'job_status', 'job_list',
                                                  'group_dashboard'})
                    tool = tools['group_dashboard'].model_dump(by_alias=True)
                    self.assertTrue(tool['annotations']['readOnlyHint'])
                    self.assertFalse(tool['annotations']['destructiveHint'])
                    self.assertFalse(tool['annotations']['openWorldHint'])
                    self.assertFalse(tool['inputSchema'].get('properties'))
                    reply = await client.call_tool('group_dashboard', {})
                    self.assertFalse(reply.model_dump(by_alias=True)['isError'])
                    self.private(reply.model_dump_json())
                    self.assertIn(self.ready, reply.model_dump_json())
                    self.assertIn('remaining_bytes', reply.model_dump_json())

        asyncio.run(asyncio.wait_for(run(), 25))
