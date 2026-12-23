"""Finite check events over real loopback SSE and MCP stdio."""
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

from proxy_workbench.web.api import server as api, v1 as apiv1
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.integrations.mcp import status as mcp_status
from tests.integrations.mcp import test_mcp_status as support


class JobEvents(unittest.TestCase):
    start = support.MonitorTest.start

    def setUp(self):
        support.MonitorTest.setUp(self)
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        conn, _ = db.open_db(home / db.DB_FILENAME)
        self.enterContext(closing(conn))
        self.store = jobs.JobStore(conn, clock=lambda: 1700000000.5)
        scope = jobs.Scope('mine', 'private-marker', 1)
        self.job = self.store.submit('check', scope, [jobs.QueueItem('private-marker')]).id
        self.hidden = self.store.submit('check', jobs.Scope('other', 'fixture', 1)).id
        manager = api.key_manager(home)
        self.addCleanup(manager.conn.close)
        token = manager.bootstrap_admin(local_trusted=True, name='fixture', permissions=('jobs.read',),
                                        scope={'collections': ['mine']})
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=token.secret))
        self.port = self.start(api.make_api_server(home, port=0)).server_port
        self.monitor = mcp_status.Monitor(api_port=self.port, job_events=True)

    def test_scoped_grouping_commits_empty_page_and_limits(self):
        first = self.monitor.events(self.job, limit=2)
        self.assertEqual([s['state'] for s in first['stages']], ['created', 'queued'])
        cursor = first['next_cursor']
        self.store.start(self.job)
        self.store.claim(self.job)
        self.store.record_observation(self.job, 'private-marker', 'private-marker')
        self.store.finish_item(self.job, 'private-marker', 'done', observation_id='private-marker')
        self.store.pause(self.job)
        second = self.monitor.events(self.job, cursor)
        self.assertEqual(second['count'], 4)
        self.assertEqual(second['stages'], [
            dict(at=1700000000, state='running', counts=dict(observations=1, done=1)),
            dict(at=1700000000, state='paused', counts={})])
        self.assertNotIn('private-marker', json.dumps(second))
        cursor = second['next_cursor']
        self.assertEqual(self.monitor.events(self.job, cursor), dict(count=0, stages=[], next_cursor=cursor))
        self.assertEqual(self.monitor.events(self.hidden), {'error': 'service_unavailable'})
        self.assertEqual(mcp_status.Monitor(api_port=self.port, job_events=True, max_bytes=8).events(self.job),
                         {'error': 'response_limit'})
        with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY='fixture-invalid'):
            self.assertEqual(self.monitor.events(self.job, cursor), {'error': 'access_denied'})

    def test_disabled_invalid_inputs_and_bad_pages(self):
        self.assertEqual(mcp_status.Monitor().events(self.job), {'error': 'disabled'})
        cursor = self.monitor.events(self.job)['next_cursor']
        with patch.object(self.monitor, '_read') as read:
            self.assertEqual(self.monitor.events(self.hidden, cursor), {'error': 'invalid_cursor'})
            self.assertEqual(self.monitor.events(self.job, cursor + 'a'), {'error': 'invalid_cursor'})
            self.assertEqual(self.monitor.events('../x'), {'error': 'invalid_job'})
            for limit in (True, 0, 51):
                self.assertEqual(self.monitor.events(self.job, limit=limit), {'error': 'invalid_limit'})
            read.assert_not_called()
            event = self.store.events(self.job)[0].to_json()
            frame = apiv1.EventStream('job:' + self.job, [event], lambda: 1)._frame(event).encode()
            for bad in (frame[:-1], frame * 2, frame.replace(b'check', b'other'), frame.replace(b'created', b'new'),
                        frame.replace(b'job.state', b'private-marker'), frame.replace(b'"seq": 1', b'"seq": true'),
                        frame.replace(b'"seq": 1', b'"seq": 1, "seq": 1'), b''):
                read.return_value = bad
                self.assertEqual(self.monitor.events(self.job, limit=1), {'error': 'invalid_response'})

    @unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP') == '1',
                         'optional MCP SDK test')
    def test_stdio_observes_new_transition(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        env = {k: v for k, v in os.environ.items() if k.startswith('WORKBENCH_TEST_OFFLINE_')
               or k in ('PYTHONPATH', 'PROXY_WORKBENCH_MCP_KEY')}
        params = StdioServerParameters(command=sys.executable, args=[
            '-B', '-m', 'proxy_workbench.mcp_status', '--api-port', str(self.port), '--job-events'], env=env)

        async def run():
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    tools = {t.name: t for t in (await client.list_tools()).tools}
                    self.assertTrue(tools['job_events'].model_dump(by_alias=True)['annotations']['readOnlyHint'])
                    first = await client.call_tool('job_events', {'job_id': self.job})
                    cursor = json.loads(first.content[0].text)['next_cursor']
                    self.store.start(self.job)
                    reply = await client.call_tool('job_events', {'job_id': self.job, 'cursor': cursor})
                    self.assertNotIn('private-marker', reply.model_dump_json())
                    self.assertEqual(json.loads(reply.content[0].text)['stages'],
                                     [dict(at=1700000000, state='running', counts={})])

        asyncio.run(asyncio.wait_for(run(), 60))
