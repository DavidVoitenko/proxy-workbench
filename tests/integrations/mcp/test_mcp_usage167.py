"""A monitor can inspect its own committed allowance without spending it."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPResponse
from http.server import ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.mcp import budget as mcp_budget, status as mcp_status
from tests.integrations.mcp import test_mcp_status as support
from tests.integrations.mcp.test_mcp_budget156 import Synchronized
from tests.integrations.mcp.test_mcp_jobs import FakeServer


class MonitorUsage(unittest.TestCase):
    start = support.MonitorTest.start

    def setUp(self):
        support.MonitorTest.setUp(self)
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'private-budget.db'
        self.now = 100.25

    def shared(self, **options):
        return mcp_status.Monitor(budget_tool=True, budget_file=self.file, now=lambda: self.now, **options)

    def stream(self):
        server = self.start(ThreadingHTTPServer(('127.0.0.1', 0), Synchronized))
        server.ready = None
        return self.shared(api_port=server.server_port, job_events=True)

    def test_explicit_read_only_tool_has_no_inputs_or_upstream(self):
        self.assertEqual(mcp_status.Monitor().budget_status(), {'error': 'disabled'})
        with self.assertRaises(ValueError):
            mcp_status.Monitor(budget_tool=1)
        sdk = {'mcp.server': SimpleNamespace(MCPServer=FakeServer),
               'mcp.types': SimpleNamespace(ToolAnnotations=dict),
               'mcp.server.mcpserver.exceptions': SimpleNamespace(ToolError=ValueError)}
        with patch.dict(sys.modules, sdk), patch.object(mcp_status, 'HTTPConnection') as conn:
            self.assertNotIn('budget_status', mcp_status.build_server(mcp_status.Monitor()).tools)
            started = []
            with patch.object(FakeServer, 'run', lambda server, transport: started.append(server), create=True):
                self.assertEqual(mcp_status.main(['--budget-tool']), 0)
                server, = started
            tool, policy = server.tools['budget_status']
            self.assertEqual(policy, dict(readOnlyHint=True, destructiveHint=False, openWorldHint=False))
            for _ in range(2):
                self.assertEqual(tool(), dict(scope='process', per_minute=30, requests_left=30,
                                              next_request_release_s=None, max_bytes=8000000, bytes_left=8000000,
                                              max_body_bytes=262144, available=True, stop_reasons=[]))
            with self.assertRaisesRegex(ValueError, 'accepts no arguments'):
                asyncio.run(server.call_tool('budget_status', {'path': 'arbitrary'}))
            conn.assert_not_called()

    def test_window_releases_one_slot_and_never_renews_bytes(self):
        mcp_budget.initialize(self.file, 2, 20)
        agent = self.shared()
        other = self.shared()
        self.assertTrue(agent._budget.request())
        self.now += 3
        self.assertTrue(other._budget.request())
        self.now = 160.20
        self.assertEqual(agent.budget_status(), dict(scope='shared_file', per_minute=2, requests_left=0,
                          next_request_release_s=1, max_bytes=20, bytes_left=20, max_body_bytes=20,
                          available=False, stop_reasons=['request_limit']))
        self.assertEqual(other._budget.reserve(20), 20)
        saved = self.file.read_bytes()
        self.assertEqual(self.shared().budget_status()['stop_reasons'], ['request_limit', 'byte_limit'])
        self.now = 160.25
        self.assertEqual(agent.budget_status(), dict(scope='shared_file', per_minute=2, requests_left=1,
                          next_request_release_s=3, max_bytes=20, bytes_left=0, max_body_bytes=0,
                          available=False, stop_reasons=['byte_limit']))
        self.now += 3
        self.assertEqual(self.shared().budget_status()['requests_left'], 2)
        self.assertEqual(self.shared().pool(), {'error': 'monitor_limit'})
        self.assertEqual(self.file.read_bytes(), saved)

    def test_stream_hold_visible_during_read_and_refunded_only_once(self):
        mcp_budget.initialize(self.file, 2, 100)
        view = self.stream()
        other = self.shared()
        reading, resume = threading.Event(), threading.Event()
        read = HTTPResponse.read

        def pause(response, amount):
            reading.set()
            self.assertTrue(resume.wait(3))
            return read(response, amount)

        with patch.object(HTTPResponse, 'read', pause), ThreadPoolExecutor(1) as pool:
            result = pool.submit(view.events, 'known')
            try:
                self.assertTrue(reading.wait(3))
                held = view.budget_status()
                self.assertEqual(held, other.budget_status())
                self.assertEqual(held['stop_reasons'], ['byte_limit'])
                self.assertEqual(held['requests_left'], 1)
                self.assertEqual(other.pool(), {'error': 'monitor_limit'})
            finally:
                resume.set()
            self.assertEqual(result.result(timeout=3), {'error': 'invalid_response'})
        for reader in (view, other, self.shared()):
            after = reader.budget_status()
            self.assertTrue(after['available'])
            self.assertEqual(after['bytes_left'], 100 - len(b'invalid'))
            self.assertEqual(after['requests_left'], 1)

    def test_watchdog_short_read_cannot_release_an_interrupted_reservation(self):
        mcp_budget.initialize(self.file, 3, 100)
        view = self.stream()
        with patch.object(mcp_status, 'time') as clock:
            clock.monotonic.return_value = 10

            def interrupted(amount):
                clock.monotonic.return_value = 30
                return b'short'

            with patch.object(HTTPResponse, 'read', side_effect=interrupted):
                self.assertEqual(view.events('known'), {'error': 'unavailable'})
        self.assertEqual(self.shared().budget_status()['bytes_left'], 0)
        self.assertEqual(self.shared().pool(), {'error': 'monitor_limit'})

    def test_bad_clock_or_missing_file_never_returns_cached_counts(self):
        mcp_budget.initialize(self.file)
        agent = self.shared()
        self.assertTrue(agent._budget.request())
        self.now -= 1
        self.assertEqual(agent.budget_status(), {'error': 'unavailable'})
        self.now += 1
        self.file.rename(self.file.with_suffix('.saved'))
        self.assertEqual(agent.budget_status(), {'error': 'unavailable'})
        self.assertFalse(self.file.exists())

    @unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP') == '1',
                         'optional MCP SDK test')
    def test_stdio_budget_status_after_restart(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        mcp_budget.initialize(self.file, 5, 50)
        self.assertEqual(mcp_budget.Budget(self.file).reserve(50), 50)
        env = {k: v for k, v in os.environ.items() if k.startswith('WORKBENCH_TEST_OFFLINE_')
               or k in ('PYTHONPATH', 'TMPDIR')}
        params = StdioServerParameters(command=sys.executable, args=[
            '-B', '-m', 'proxy_workbench.mcp_status', '--budget-tool', '--budget-file', str(self.file)], env=env)

        async def run():
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    tool = next(t for t in (await client.list_tools()).tools if t.name == 'budget_status')
                    spec = tool.model_dump(by_alias=True)
                    self.assertTrue(spec['annotations']['readOnlyHint'])
                    self.assertFalse(spec['inputSchema'].get('properties'))
                    reply = await client.call_tool('budget_status', {})
                    self.assertEqual(json.loads(reply.content[0].text), self.shared().budget_status())
                    self.assertNotIn(str(self.file), reply.model_dump_json())

        asyncio.run(asyncio.wait_for(run(), 25))
