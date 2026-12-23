"""Compact job listing over the read-only MCP monitor: loopback stubs and real handlers only."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from proxy_workbench.web.api import server as api
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.jobs import store as jobs
from proxy_workbench.integrations.mcp import status as mcp_status
from tests.support.offline_guard import offline_network

MARKER = 'never-forward-me'


def row(job_id, state, **extra):
    """A compact API row; everything but id and state must be dropped."""
    data = dict(id=job_id, state=state, kind=MARKER, profile_id=MARKER, profile_revision=1,
                collection_id=MARKER, created_at=1.0, started_at=None, finished_at=None,
                stream='job:' + job_id, filters={'url': 'http://' + MARKER})
    data.update(extra)
    return data


class Pages(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.server.calls.append((self.path, self.headers.get('Authorization')))
        code, body = self.server.answer(self.path)
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def paged(rows, size):
    """Serve ``rows`` in pages of ``size`` with opaque cursors, like /v1/jobs."""
    def answer(path):
        query = parse_qs(urlsplit(path).query)
        start = int(query.get('cursor', ['c0'])[0][1:])
        stop = start + size
        return 200, dict(items=rows[start:stop], total=len(rows), stream_id='jobs',
                         next_cursor=f'c{stop}' if stop < len(rows) else None)
    return answer


class LoopbackCase(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY='scope-fixture'))

    def start(self, server):
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def stub(self, answer):
        server = self.start(ThreadingHTTPServer(('127.0.0.1', 0), Pages))
        server.calls = []
        server.answer = answer
        return server

    def monitor(self, server, **limits):
        return mcp_status.Monitor(api_port=server.server_port, gateway_port=1, **limits)


class MonitorJobsTest(LoopbackCase):
    def test_state_list_matches_the_engine(self):
        self.assertEqual(mcp_status.JOB_STATES, jobs.JOB_STATES)

    def test_pages_filter_and_newest_first_without_parameters(self):
        rows = [row(f'job-{n:02d}', 'running' if n % 3 == 0 else 'succeeded') for n in range(7)]
        server = self.stub(paged(rows, 3))
        with patch.object(mcp_status, 'LIST_PAGE', 3):
            view = self.monitor(server)
            everything = view.jobs()
            running = view.jobs('running', 2)
        self.assertEqual(everything['items'][0], {'id': 'job-06', 'state': 'running'})
        self.assertEqual([item['id'] for item in everything['items']], [f'job-{n:02d}' for n in range(6, -1, -1)])
        self.assertEqual(everything['states'], {'running': 3, 'succeeded': 4})
        self.assertEqual((everything['total'], everything['scanned'], everything['complete']), (7, 7, True))
        self.assertEqual(running['items'], [{'id': 'job-06', 'state': 'running'},
                                            {'id': 'job-03', 'state': 'running'}])
        self.assertEqual(running['states'], everything['states'])
        self.assertNotIn(MARKER, json.dumps([everything, running]))
        self.assertEqual(set(everything), {'items', 'total', 'scanned', 'complete', 'states'})
        self.assertEqual(server.calls[:3], [('/v1/jobs?compact=true&limit=3', 'Bearer scope-fixture'),
                                            ('/v1/jobs?compact=true&limit=3&cursor=c3', 'Bearer scope-fixture'),
                                            ('/v1/jobs?compact=true&limit=3&cursor=c6', 'Bearer scope-fixture')])

    def test_scan_stops_after_the_page_budget(self):
        rows = [row(f'job-{n}', 'queued') for n in range(30)]
        server = self.stub(paged(rows, 2))
        with patch.object(mcp_status, 'LIST_PAGE', 2):
            result = self.monitor(server).jobs(limit=1)
        self.assertEqual(len(server.calls), mcp_status.LIST_PAGES)
        self.assertEqual(result, {'items': [{'id': 'job-7', 'state': 'queued'}], 'total': 30,
                                  'scanned': 8, 'complete': False, 'states': {'queued': 8}})

    def test_arguments_are_checked_before_any_request(self):
        server = self.stub(paged([], 1))
        view = self.monitor(server)
        for state in ('bogus', 'RUNNING', '', 1, ['running']):
            self.assertEqual(view.jobs(state), {'error': 'invalid_state'})
        for limit in (0, 51, -1, True, '5', 2.0, None):
            self.assertEqual(view.jobs(None, limit), {'error': 'invalid_limit'})
        self.assertEqual(server.calls, [])
        self.assertEqual(view.jobs(), {'items': [], 'total': 0, 'scanned': 0, 'complete': True, 'states': {}})

    def test_untrusted_pages_are_rejected_whole(self):
        good = row('job-a', 'running')
        bodies = [
            {'items': [row('../etc', 'running')], 'total': 1},
            {'items': [row('job a', 'running')], 'total': 1},
            {'items': [row('x' * 129, 'running')], 'total': 1},
            {'items': [row('job-a', 'exploded')], 'total': 1},
            {'items': [row('job-a', None)], 'total': 1},
            {'items': [good, good], 'total': 2},
            {'items': [['job-a', 'running']], 'total': 1},
            {'items': {'job-a': 'running'}, 'total': 1},
            {'items': [good], 'total': -1},
            {'items': [good], 'total': True},
            {'items': [good], 'total': '1'},
            {'items': [good], 'total': 2, 'next_cursor': 'c1&limit=1000'},
            {'items': [good], 'total': 2, 'next_cursor': 'http://' + MARKER},
            {'items': [good], 'total': 2, 'next_cursor': 7},
            {'items': [], 'total': 2, 'next_cursor': 'again'},
            {'items': [good] * (mcp_status.LIST_PAGE + 1), 'total': 1},
            {'error': MARKER},
        ]
        current = [None]
        server = self.stub(lambda path: (200, current[0]))
        view = self.monitor(server, per_minute=600)
        for body in bodies:
            current[0] = body
            self.assertEqual(view.jobs(), {'error': 'invalid_response'}, body)
        current[0] = b'[1, 2]'
        self.assertEqual(view.jobs(), {'error': 'invalid_response'})
        current[0] = b'not json'
        self.assertEqual(view.jobs(), {'error': 'unavailable'})

    def test_errors_keys_and_quotas_reuse_the_monitor_rules(self):
        status = [403]
        server = self.stub(lambda path: (status[0], {'error': MARKER}))
        moment = [0]
        view = self.monitor(server, per_minute=2, now=lambda: moment[0])
        self.assertEqual(view.jobs(), {'error': 'access_denied'})
        status[0] = 429
        self.assertEqual(view.jobs(), {'error': 'service_limit'})
        self.assertEqual(view.jobs(), {'error': 'monitor_limit'})
        self.assertEqual(len(server.calls), 2)
        moment[0] = 60
        with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=''):
            self.assertEqual(view.jobs(), {'error': 'job_key_required'})
        self.assertEqual(len(server.calls), 2)
        tight = self.monitor(self.stub(paged([row('job-a', 'queued')], 1)), max_bytes=10)
        self.assertEqual(tight.jobs(), {'error': 'response_limit'})

    def test_previous_tool_accepts_every_engine_state(self):
        current = ['created']
        server = self.stub(lambda path: (200, {'state': current[0], 'checked': 1}))
        view = self.monitor(server, per_minute=600)
        for state in jobs.JOB_STATES:
            current[0] = state
            self.assertEqual(view.job('job-1'), {'state': state, 'checked': 1})
        current[0] = 'exploded'
        self.assertEqual(view.job('job-1'), {'error': 'invalid_response'})

    def test_production_listing_keeps_key_scope(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        db.migrate(home)
        conn = db.connect(home)
        try:
            store = jobs.JobStore(conn, clock=itertools.count(1.0).__next__)
            created = [store.submit('scan', jobs.Scope(group, 'profile', 1, filters={'label': MARKER})).id
                       for group in ('mine', 'theirs', 'mine')]
        finally:
            conn.close()
        manager = api.key_manager(home)
        self.addCleanup(manager.conn.close)
        reader = manager.bootstrap_admin(local_trusted=True, name='mcp-jobs', permissions=('jobs.read',),
                                         scope={'collections': ['mine']})
        control = self.start(api.make_api_server(home, port=0))
        view = mcp_status.Monitor(api_port=control.server_port, gateway_port=1)
        with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY=reader.secret):
            listed = view.jobs()
            self.assertEqual(view.jobs('running'), dict(listed, items=[]))
        self.assertEqual([item['id'] for item in listed['items']], [created[2], created[0]])
        self.assertEqual((listed['total'], listed['scanned'], listed['complete']), (2, 2, True))
        self.assertEqual(set(listed['states']), {listed['items'][0]['state']})
        self.assertNotIn(MARKER, json.dumps(listed))
        self.assertNotIn('theirs', json.dumps(listed))
        with patch.dict(os.environ, PROXY_WORKBENCH_MCP_KEY='pwb-not-a-key'):
            self.assertEqual(view.jobs(), {'error': 'access_denied'})


class FakeServer:
    def __init__(self, name, version):
        self.tools = {}

    def tool(self, annotations):
        def register(function):
            self.tools[function.__name__] = (function, annotations)
            return function
        return register


class RegistrationTest(unittest.TestCase):
    def test_tools_are_read_only_and_job_list_is_wired(self):
        server_module = types.ModuleType('mcp.server')
        server_module.MCPServer = FakeServer
        types_module = types.ModuleType('mcp.types')
        types_module.ToolAnnotations = lambda **flags: flags
        calls = []

        class Recorder:
            def jobs(self, state, limit):
                calls.append((state, limit))
                return {'items': []}

        with patch.dict(sys.modules, {'mcp': types.ModuleType('mcp'), 'mcp.server': server_module,
                                      'mcp.types': types_module}):
            server = mcp_status.build_server(Recorder())
        self.assertEqual(set(server.tools), {'pool_status', 'gateway_status', 'job_status', 'job_list'})
        for function, flags in server.tools.values():
            self.assertEqual(flags, dict(readOnlyHint=True, destructiveHint=False, openWorldHint=False))
        job_list = server.tools['job_list'][0]
        self.assertEqual(job_list(), {'items': []})
        self.assertEqual(job_list('failed', 5), {'items': []})
        self.assertEqual(calls, [(None, 20), ('failed', 5)])


@unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP') == '1',
                     'optional MCP SDK test')
class StdioDialogTest(LoopbackCase):
    """Raw newline-delimited JSON-RPC against the real stdio server process."""

    def test_json_rpc_dialog(self):
        server = self.stub(paged([row('job-a', 'queued'), row('job-b', 'failed')], 250))
        env = {k: v for k, v in os.environ.items() if k.startswith('WORKBENCH_TEST_OFFLINE_') or k == 'PYTHONPATH'}
        env['PROXY_WORKBENCH_MCP_KEY'] = 'scope-fixture'
        process = subprocess.Popen(
            [sys.executable, '-m', 'proxy_workbench.mcp_status', '--api-port', str(server.server_port),
             '--gateway-port', '1'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, env=env, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait, 10)
        self.addCleanup(process.stdin.close)

        def send(message):
            process.stdin.write(json.dumps(dict(jsonrpc='2.0', **message)) + '\n')
            process.stdin.flush()

        def reply(number):
            while True:
                line = process.stdout.readline()
                self.assertTrue(line, 'server closed the stream')
                message = json.loads(line)
                if message.get('id') == number:
                    self.assertNotIn('error', message)
                    return message['result']

        send(dict(id=1, method='initialize', params=dict(
            protocolVersion='2025-06-18', capabilities={},
            clientInfo=dict(name='synthetic', version='0'))))
        self.assertIn('tools', reply(1)['capabilities'])
        send(dict(method='notifications/initialized'))
        send(dict(id=2, method='tools/list'))
        tools = {tool['name']: tool for tool in reply(2)['tools']}
        self.assertIn('job_list', tools)
        self.assertTrue(tools['job_list']['annotations']['readOnlyHint'])
        send(dict(id=3, method='tools/call', params=dict(name='job_list', arguments=dict(state='failed', limit=5))))
        result = reply(3)
        self.assertFalse(result.get('isError'))
        text = json.dumps(result)
        self.assertIn('job-b', text)
        self.assertNotIn('job-a', text)
        self.assertNotIn(MARKER, text)
        self.assertEqual(server.calls, [('/v1/jobs?compact=true&limit=250', 'Bearer scope-fixture')])


if __name__ == '__main__':
    unittest.main()
