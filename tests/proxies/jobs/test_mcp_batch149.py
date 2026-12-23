"""One scoped, conditional progress request per MCP call, including through stdio."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import ThreadingHTTPServer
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
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.integrations.mcp import status as mcp_status
from tests.integrations.mcp import test_mcp_status as support


class Tagged(support.Stub):
    def end_headers(self):
        self.server.validators.append(self.headers.get('If-None-Match'))
        self.send_header('ETag', self.server.tag)
        super().end_headers()


def snapshot():
    totals = dict(total=2, finished=1, unfinished=1)
    counts = dict.fromkeys(jobs.ITEM_STATES, 0)
    counts.update(pending=1, blocked=1)
    progress = dict(**totals, by_state=counts, last_seq=5, error='private-marker')
    return dict(requested=2, visible=1, totals=totals, items=[
        dict(id='one', status=200, state='running', kind='private-marker', progress=progress,
             stop_reason='private-marker', proxy='192.0.2.1:8080'),
        dict(id='two', status=404, code='E_STATE_NOT_FOUND', detail='private-marker')])


class Batch(unittest.TestCase):
    setUp = support.MonitorTest.setUp
    start = support.MonitorTest.start

    def stub(self):
        server = self.start(ThreadingHTTPServer(('127.0.0.1', 0), Tagged))
        server.calls, server.validators = [], []
        server.tag = '"' + 'a' * 32 + '"'
        server.response = 200, json.dumps(snapshot()).encode()
        return server

    def test_explicit_opt_in_inputs_and_shared_budgets(self):
        with self.assertRaises(ValueError):
            mcp_status.Monitor(job_batch=1)
        self.assertEqual(mcp_status.Monitor().batch(['one']), {'error': 'disabled'})
        server = self.stub()
        view = mcp_status.Monitor(api_port=server.server_port, job_batch=True, per_minute=2)
        ids = ['one', 'two']
        for bad in (None, 'one', [], [True], ['one', 'one'], ['a,b'], ['a?x'], ['a/b'],
                    ['x' * 129], [str(i) for i in range(51)]):
            self.assertEqual(view.batch(bad), {'error': 'invalid_jobs'})
        for bad in (True, '1', -1, 15.1, float('nan'), float('inf')):
            self.assertEqual(view.batch(ids, wait_s=bad), {'error': 'invalid_wait'})
        with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=''):
            self.assertEqual(view.batch(ids), {'error': 'job_key_required'})
        self.assertFalse(server.calls)
        page = view.batch(ids, wait_s=15)
        self.assertEqual(set(page), {'changed', 'next_cursor', 'requested', 'visible', 'items', 'totals'})
        self.assertNotIn('private-marker', json.dumps(page))
        self.assertNotIn('192.0.2.1', json.dumps(page))
        self.assertNotIn('last_seq', json.dumps(page))
        self.assertNotIn('a' * 32, json.dumps(page))
        self.assertEqual(page['items'][1], dict(id='two', status=404))
        cursor = page['next_cursor']
        for bad in (True, 'b' * 32, cursor + 'x'):
            self.assertEqual(view.batch(ids, bad), {'error': 'invalid_cursor'})
        self.assertEqual(view.batch(ids[::-1], cursor), {'error': 'invalid_cursor'})
        with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY='new-fixture'):
            self.assertEqual(view.batch(ids, cursor), {'error': 'invalid_cursor'})
        server.response = 304, b''
        self.assertEqual(view.batch(ids, cursor, 12), dict(changed=False, next_cursor=cursor))
        self.assertEqual(view.pool(), {'error': 'monitor_limit'})
        self.assertEqual(server.validators, [None, server.tag])
        self.assertEqual(server.calls, [('/v1/jobs/progress?ids=one,two' + suffix, 'Bearer scope-fixture', None)
                                        for suffix in ('', '&wait_s=12')])
        server.response = 200, json.dumps(snapshot()).encode()
        tight = mcp_status.Monitor(api_port=server.server_port, job_batch=True, max_bytes=8)
        self.assertEqual(tight.batch(ids), {'error': 'response_limit'})

    def test_invalid_snapshots_and_conditional_responses(self):
        server = self.stub()
        view = mcp_status.Monitor(api_port=server.server_port, job_batch=True)
        ids = ['one', 'two']
        cursor = view.batch(ids)['next_cursor']
        for field, update in (
                ('page', dict(requested=1)), ('page', dict(visible=True)), ('totals', dict(total=3)),
                ('visible', dict(state='private-marker')), ('visible', dict(id='two')),
                ('hidden', dict(code='private-marker')), ('visible', dict(status=200.0)),
                ('progress', dict(last_seq=False)), ('progress', dict(finished=0, unfinished=2)),
                ('by_state', dict(private_marker=0)), ('by_state', dict(blocked=True))):
            with self.subTest(field=field, update=update):
                page = snapshot()
                row, hidden = page['items']
                parts = dict(page=page, visible=row, hidden=hidden, progress=row['progress'],
                             by_state=row['progress']['by_state'], totals=page['totals'])
                parts[field].update(update)
                server.response = 200, json.dumps(page).encode()
                self.assertEqual(view.batch(ids), {'error': 'invalid_response'})
        server.response = 200, json.dumps(snapshot()).replace('"visible": 1', '"visible": 0, "visible": 1').encode()
        self.assertEqual(view.batch(ids), {'error': 'invalid_response'})
        server.response = 304, b''
        self.assertEqual(view.batch(ids), {'error': 'invalid_response'})
        server.tag = '"' + 'b' * 32 + '"'
        self.assertEqual(view.batch(ids, cursor), {'error': 'invalid_response'})
        server.tag = 'private-marker'
        server.response = 200, json.dumps(snapshot()).encode()
        self.assertEqual(view.batch(ids), {'error': 'invalid_response'})
        for code, error in ((403, 'access_denied'), (429, 'service_limit'), (302, 'service_unavailable')):
            server.response = code, b'private-marker'
            self.assertEqual(view.batch(ids, cursor), {'error': error})

    def fixture(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        conn, _ = db.open_db(home / db.DB_FILENAME)
        self.store = jobs.JobStore(self.enterContext(closing(conn)))
        self.job = self.store.submit('check', jobs.Scope('mine', 'private-marker', 1),
                                     [jobs.QueueItem('private-marker')]).id
        hidden = self.store.submit('check', jobs.Scope('other', 'fixture', 1), [jobs.QueueItem('other')]).id
        self.ids = [self.job, hidden, 'missing']
        self.manager = api.key_manager(home)
        self.addCleanup(self.manager.conn.close)
        admin = self.manager.bootstrap_admin(local_trusted=True)
        self.actor = self.manager.authenticate(admin.secret)
        self.key = self.manager.create(actor=self.actor, name='reader', permissions=('jobs.read',),
                                       scope={'collections': ['mine']})
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=self.key.secret))
        self.server = self.start(api.make_api_server(home, port=0))

    def test_wait_wakes_on_commit_and_refreshes_permissions(self):
        self.fixture()
        view = mcp_status.Monitor(api_port=self.server.server_port, job_batch=True)
        second = self.store.submit('check', jobs.Scope('mine', 'second', 1),
                                   [jobs.QueueItem('a'), jobs.QueueItem('b')])
        ids = self.ids + [f'absent-{i}' for i in range(46)] + [second.id]
        first = view.batch(ids)
        self.assertEqual((first['requested'], first['visible']), (50, 2))
        self.assertEqual(first['totals'], dict(total=3, finished=0, unfinished=3))
        self.assertEqual(first['items'][1:-1], [dict(id=job, status=404) for job in ids[1:-1]])
        service = self.server.workbench_service
        original = service._op_jobs_progress
        sampled = threading.Event()

        def sample(call):
            page = original(call)
            sampled.set()
            return page

        with patch.object(service, '_op_jobs_progress', sample), ThreadPoolExecutor(1) as worker:
            pending = worker.submit(view.batch, ids, first['next_cursor'], 5)
            self.assertTrue(sampled.wait(3))
            self.store.start(self.job)
            update = pending.result(8)
            self.assertTrue(update['changed'])
            self.assertEqual(update['items'][0]['state'], 'running')
            sampled.clear()
            pending = worker.submit(view.batch, ids, update['next_cursor'], 1)
            self.assertTrue(sampled.wait(3))
            self.manager.revoke(self.key.info.id, actor=self.actor)
            self.assertEqual(pending.result(5), {'error': 'access_denied'})

    @unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP') == '1',
                         'optional MCP SDK test')
    def test_stdio_scoped_queue_and_unchanged_reply(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        self.fixture()
        env = {k: v for k, v in os.environ.items() if k.startswith('WORKBENCH_TEST_OFFLINE_')
               or k in ('PYTHONPATH', 'PROXY_WORKBENCH_MCP_KEY')}
        params = StdioServerParameters(command=sys.executable, args=[
            '-B', '-m', 'proxy_workbench.mcp_status', '--api-port', str(self.server.server_port), '--job-batch'], env=env)

        async def run():
            async with stdio_client(params) as streams:
                async with ClientSession(*streams) as client:
                    await client.initialize()
                    tools = {t.name: t for t in (await client.list_tools()).tools}
                    spec = tools['job_batch'].model_dump(by_alias=True)
                    self.assertTrue(spec['annotations']['readOnlyHint'])
                    self.assertFalse(spec['annotations']['openWorldHint'])
                    self.assertEqual(set(spec['inputSchema']['properties']), {'job_ids', 'cursor', 'wait_s'})
                    for extra in ({'wait_s': True}, {'collection': 'other'}):
                        result = await client.call_tool('job_batch', dict(job_ids=self.ids, **extra))
                        self.assertTrue(result.model_dump(by_alias=True)['isError'])
                    first = await client.call_tool('job_batch', dict(job_ids=self.ids))
                    cursor = json.loads(first.content[0].text)['next_cursor']
                    args = dict(job_ids=self.ids, cursor=cursor, wait_s=.1)
                    idle = await client.call_tool('job_batch', args)
                    self.assertEqual(json.loads(idle.content[0].text), dict(changed=False, next_cursor=cursor))
                    self.store.start(self.job)
                    self.store.claim(self.job)
                    self.store.finish_item(self.job, 'private-marker', 'failed', error_code='private-marker')
                    reply = await client.call_tool('job_batch', args)
                    self.assertNotIn('private-marker', reply.model_dump_json())
                    self.assertNotIn(self.key.secret, reply.model_dump_json())
                    page = json.loads(reply.content[0].text)
                    self.assertEqual(page['items'][0]['progress']['by_state']['failed'], 1)
                    self.assertEqual(page['totals'], dict(total=1, finished=1, unfinished=0))
                    self.assertEqual(page['visible'], 1)

        control = self.server.control_api
        with patch.object(control, 'handle', wraps=control.handle) as handle:
            asyncio.run(asyncio.wait_for(run(), 30))
            self.assertEqual(handle.call_count, 3)


if __name__ == '__main__':
    unittest.main()
