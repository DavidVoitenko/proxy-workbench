"""One scoped, read-only snapshot, without private job fields or raw errors."""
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


def sample():
    counts = dict.fromkeys(jobs.ITEM_STATES, 0)
    counts.update(done=4, pending=1, probing=1, blocked=1, unreachable=3, partial=1)
    return dict(id='test-1', kind='check', state='running', scope={'filters': ['private-marker']},
                collection_id='private-marker', error_detail='private-marker', pending=200,
                progress=dict(total=11, finished=9, unfinished=2, by_state=counts, last_seq=400))


EXPECTED = dict(state='running', paused=False, total=11, finished=9, unfinished=2,
                issues=[dict(state='unreachable', count=3), dict(state='blocked', count=1),
                        dict(state='partial', count=1)])


class SummaryTest(unittest.TestCase):
    setUp = support.MonitorTest.setUp
    start = support.MonitorTest.start
    stub = support.MonitorTest.stub

    def test_explicit_opt_in_and_shared_limits(self):
        server = self.stub()
        server.response = 200, json.dumps(sample()).encode()
        with self.assertRaises(ValueError):
            mcp_status.Monitor(job_summary='yes')
        self.assertEqual(mcp_status.Monitor(api_port=server.server_port).summary('test-1'), {'error': 'disabled'})
        monitor = mcp_status.Monitor(api_port=server.server_port, job_summary=True, per_minute=1)
        for job in ('../jobs', 'abc?target', 'a/b', '\n', True, 'x' * 129):
            self.assertEqual(monitor.summary(job), {'error': 'invalid_job'})
        self.assertEqual(server.calls, [])
        self.assertEqual(monitor.summary('test-1'), EXPECTED)
        self.assertEqual(monitor.pool(), {'error': 'monitor_limit'})
        self.assertEqual(server.calls, [('/v1/jobs/test-1?progress=true', 'Bearer scope-fixture', None)])
        tight = mcp_status.Monitor(api_port=server.server_port, job_summary=True, max_bytes=8)
        self.assertEqual(tight.summary('test-1'), {'error': 'response_limit'})
        with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=''):
            self.assertEqual(tight.summary('test-1'), {'error': 'job_key_required'})
        self.assertEqual(len(server.calls), 2)

    def test_malformed_or_mismatched_response_fails_closed(self):
        server = self.stub()
        monitor = mcp_status.Monitor(api_port=server.server_port, job_summary=True)
        for change in (dict(id='other'), dict(kind='collect'), dict(state='private-marker'),
                       dict(progress=None), dict(error='private-marker')):
            server.response = 200, json.dumps(dict(sample(), **change)).encode()
            self.assertEqual(monitor.summary('test-1'), {'error': 'invalid_response'})
        for change in (dict(total=11.0), dict(finished=8, unfinished=3), dict(unfinished=3), dict(total=2**53)):
            value = sample()
            value['progress'].update(change)
            server.response = 200, json.dumps(value).encode()
            self.assertEqual(monitor.summary('test-1'), {'error': 'invalid_response'})
        for change in (dict(blocked=True), dict(blocked=-1, done=6), dict(private_marker=0), dict(done='4')):
            value = sample()
            value['progress']['by_state'].update(change)
            server.response = 200, json.dumps(value).encode()
            self.assertEqual(monitor.summary('test-1'), {'error': 'invalid_response'})
        server.response = 200, json.dumps(sample()).replace('"done": 4', '"done": 0, "done": 4').encode()
        self.assertEqual(monitor.summary('test-1'), {'error': 'invalid_response'})
        for code, error in ((403, 'access_denied'), (429, 'service_limit'), (302, 'service_unavailable')):
            server.response = code, b'private-marker'
            self.assertEqual(monitor.summary('test-1'), {'error': error})

    def test_scoped_api_paused_queue_without_execution_checkpoint(self):
        self.assertEqual(set(jobs.TERMINAL_ITEM_STATES), set(mcp_status._FINISHED))
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        db.migrate(home)
        store = jobs.JobStore(self.enterContext(closing(db.connect(home))))
        job = store.submit('check', jobs.Scope('mine', 'fixture', 1, filters={'note': 'private-marker'}),
                           [jobs.QueueItem('one'), jobs.QueueItem('two')])
        other = store.submit('check', jobs.Scope('other', 'fixture', 1))
        store.start(job.id)
        store.claim(job.id, item_id='one')
        store.finish_item(job.id, 'one', 'failed', error_code='private-marker')
        store.pause(job.id)
        before = store.last_seq(job.id)
        manager = api.key_manager(home)
        self.addCleanup(manager.conn.close)
        token = manager.bootstrap_admin(local_trusted=True, name='fixture', permissions=('jobs.read',),
                                        scope={'collections': ['mine']})
        server = self.start(api.make_api_server(home, port=0))
        monitor = mcp_status.Monitor(api_port=server.server_port, job_summary=True)
        with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=token.secret):
            self.assertEqual(monitor.summary(job.id), dict(state='paused', paused=True, total=2, finished=1,
                             unfinished=1, issues=[dict(state='failed', count=1)]))
            self.assertEqual(monitor.summary(other.id), {'error': 'service_unavailable'})
        self.assertEqual(store.last_seq(job.id), before)

    @unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP') == '1',
                         'optional MCP SDK test')
    def test_stdio_flag_and_projection(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        server = self.stub()
        server.response = 200, json.dumps(sample()).encode()
        env = {k: v for k, v in os.environ.items() if k.startswith('WORKBENCH_TEST_OFFLINE_') or k == 'PYTHONPATH'}
        env['PROXY_WORKBENCH_MCP_KEY'] = 'scope-fixture'
        params = StdioServerParameters(command=sys.executable, args=[
            '-B', '-m', 'proxy_workbench.mcp_status', '--api-port', str(server.server_port), '--job-summary'], env=env)

        async def run():
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    tools = {t.name: t for t in (await client.list_tools()).tools}
                    spec = tools['job_summary'].model_dump(by_alias=True)
                    self.assertTrue(spec['annotations']['readOnlyHint'])
                    self.assertFalse(spec['annotations']['destructiveHint'])
                    self.assertEqual(list(spec['inputSchema']['properties']), ['job_id'])
                    result = await client.call_tool('job_summary', {'job_id': 'test-1'})
                    self.assertNotIn('private-marker', result.model_dump_json())
                    self.assertEqual(json.loads(result.model_dump(by_alias=True)['content'][0]['text']), EXPECTED)

        asyncio.run(asyncio.wait_for(run(), 25))
