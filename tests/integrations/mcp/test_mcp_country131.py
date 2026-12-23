"""One filtered page over the real local API, counters only over MCP."""
import asyncio
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base import admission as core
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.integrations.mcp import status as mcp_status
from tests.integrations.mcp import test_mcp_status as support
from tests.support import web_support as ws
from tests.web.api.test_apiv1_service import FakeKeys


class CountryStatus(unittest.TestCase):
    setUp = support.MonitorTest.setUp
    start = support.MonitorTest.start
    stub = support.MonitorTest.stub

    def production(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        now = time.time()
        rows = [dict(ws.measurement(f'http://192.0.2.{i+1}:8080', now=now, country=country,
                                    valid_for=-5 if i == 6 else 600), collection_id='mine')
                for i, country in enumerate(['DE'] * 7 + ['FR'])]
        scope = exportsvc.ExportScope(core.Scope('mine', ws.profile_id(), 1))
        artifact = exportsvc.write_snapshot(home / 'exports', rows, scope=scope, now=now,
                                            options=exportsvc.ExportOptions(readonly=False))
        exportsvc.publish(artifact, home / 'exports', confirm=True)
        keys = FakeKeys([apiv1.Principal(key, permissions=frozenset({permission}), collections=(collection,))
                         for key, permission, collection in [('scope-fixture', 'read.results', 'mine'),
                                                             ('other', 'read.results', 'other'),
                                                             ('denied', 'jobs.read', 'mine')]])
        with patch.object(api, 'LegacyKeyStore', return_value=keys):
            return self.start(api.make_api_server(home, host='127.0.0.1', port=0)).server_port

    def test_scoped_fresh_total_not_first_page_size(self):
        monitor = mcp_status.Monitor(api_port=self.production(), country_status=True)
        self.assertEqual(monitor.country('de', 5), dict(available=6, enough=True, shortfall=0))
        self.assertEqual(monitor.country('FR', 5), dict(available=1, enough=False, shortfall=4))
        with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY='other'):
            self.assertEqual(monitor.country('DE'), dict(available=0, enough=False, shortfall=1))
        with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY='denied'):
            self.assertEqual(monitor.country('DE'), {'error': 'access_denied'})

    def test_arguments_and_untrusted_response_are_bounded(self):
        server = self.stub()
        view = mcp_status.Monitor(api_port=server.server_port, country_status=True)
        self.assertEqual(mcp_status.Monitor().country('DE'), {'error': 'disabled'})
        for invalid in ('DE,FR', 'de&limit=5', 'ß', '', None):
            self.assertEqual(view.country(invalid), {'error': 'invalid_country'})
        for invalid in (False, 0, -1, 2**53, '5'):
            self.assertEqual(view.country('DE', invalid), {'error': 'invalid_minimum'})
        self.assertEqual(server.calls, [])
        first = dict(country='DE', freshness='fresh', proxy='private')
        page = dict(items=[first], total=1, state='complete', next_cursor=None)
        for change in (dict(total=True), dict(items=[]), dict(total=2), dict(state='stale'),
                       dict(items=[dict(first, country='FR')]), dict(items=[dict(first, freshness='expired')])):
            server.response = 200, json.dumps(dict(page, **change)).encode()
            self.assertEqual(view.country('de'), {'error': 'invalid_response'})
        self.assertEqual(server.calls[0], ('/v1/results?country=DE&limit=1', 'Bearer scope-fixture', None))
        tight = mcp_status.Monitor(api_port=server.server_port, country_status=True, per_minute=1, max_bytes=8)
        self.assertEqual(tight.country('DE'), {'error': 'response_limit'})
        self.assertEqual(tight.country('DE'), {'error': 'monitor_limit'})

    @unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP') == '1',
                         'optional MCP SDK test')
    def test_stdio_projects_only_counts_and_threshold(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        env = {k: v for k, v in os.environ.items() if k.startswith('WORKBENCH_TEST_OFFLINE_')
               or k in ('PYTHONPATH', 'PROXY_WORKBENCH_MCP_KEY')}
        params = StdioServerParameters(command=sys.executable, args=[
            '-B', '-m', 'proxy_workbench.mcp_status', '--api-port', str(self.production()), '--country-status'], env=env)

        async def run():
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    tools = {t.name: t for t in (await client.list_tools()).tools}
                    spec = tools['country_status'].model_dump(by_alias=True)
                    self.assertTrue(spec['annotations']['readOnlyHint'])
                    reply = await client.call_tool('country_status', {'country': 'de', 'minimum': 7})
                    self.assertEqual(json.loads(reply.content[0].text), dict(available=6, enough=False, shortfall=1))
                    for marker in ('192.0.2.', 'scope-fixture', 'mine', '.generation-'):
                        self.assertNotIn(marker, reply.model_dump_json())

        asyncio.run(asyncio.wait_for(run(), 45))
