"""Finite local agent budgets, including real simultaneous loopback reads."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import AsyncExitStack, ExitStack, closing, redirect_stderr
from http.server import ThreadingHTTPServer
import importlib.util
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.integrations.mcp import status as mcp_status
from tests.integrations.mcp import test_mcp_status as support


_BODY = b'{"state":"ok","available":1,"private":"never-save-this"}'
_OK = {'state': 'ok', 'available': 1}
_LIMIT = {'error': 'monitor_limit'}


class Synchronized(support.Stub):
    def do_GET(self):
        if self.server.ready:
            self.server.ready.wait(timeout=3)
        if self.path.startswith('/v1/jobs/known/events?'):
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.send_header('X-Workbench-Stream', 'job:known')
            self.end_headers()
            self.wfile.write(b'invalid')
            return
        super().do_GET()


_ONE_READ = """
import json, sys
try:
    from proxy_workbench.integrations.mcp.status import Monitor
    monitor = Monitor(budget_file=sys.argv[1], api_port=int(sys.argv[2]))
    if sys.argv[3:] == ['ready']:
        print('ready', flush=True)
        if sys.stdin.readline() != 'go\\n':
            raise RuntimeError
    print(json.dumps(monitor.pool()))
except Exception as exc:
    parts, seen, cur = [], set(), exc
    while cur is not None and id(cur) not in seen:
        seen.add(id(cur))
        name = type(cur).__name__
        code = getattr(cur, 'sqlite_errorname', None)
        parts.append(f'{name}:{code}' if type(code) is str else name)
        cur = cur.__cause__ or cur.__context__
    print(' '.join(parts), file=sys.stderr)
    raise SystemExit(1) from None
"""


class AgentBudget(unittest.TestCase):
    start = support.MonitorTest.start

    def setUp(self):
        support.MonitorTest.setUp(self)
        self.file = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'agent.sqlite3'
        self.server = self.start(ThreadingHTTPServer(('127.0.0.1', 0), Synchronized))
        self.server.response = 200, _BODY
        self.server.calls = []
        self.server.ready = None

    def create(self, rate, size):
        self.assertEqual(mcp_status.main(['--init-budget', str(self.file), '--per-minute', str(rate),
                                          '--max-bytes', str(size)]), 0)

    def _safe_stderr(self, err):
        detail = err.strip()
        return detail if detail and all(c.isalnum() or c in '_: ' for c in detail) else ''

    def read(self):
        try:
            result = subprocess.run([sys.executable, '-c', _ONE_READ, str(self.file), str(self.server.server_port)],
                                    capture_output=True, check=True, timeout=20, text=True)
        except subprocess.CalledProcessError as exc:
            detail = self._safe_stderr(exc.stderr)
            if detail:
                exc.add_note(detail)
            raise
        return json.loads(result.stdout)

    def read_pair_after_ready(self):
        # Launch both interpreters before waiting. A slow import must not
        # decide which process gets to spend the shared request allowance.
        deadline = time.monotonic() + 20

        def left():
            return max(0, deadline - time.monotonic())

        with ThreadPoolExecutor(2) as pool, ExitStack() as stack:
            procs = []
            for _ in range(2):
                proc = stack.enter_context(subprocess.Popen(
                    [sys.executable, '-c', _ONE_READ, str(self.file), str(self.server.server_port), 'ready'],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
                stack.callback(lambda child=proc: child.kill() if child.poll() is None else None)
                procs.append(proc)
            ready = [pool.submit(proc.stdout.readline) for proc in procs]
            for proc, line in zip(procs, ready):
                if line.result(timeout=left()) != 'ready\n':
                    self.fail(self._safe_stderr(proc.communicate(timeout=left())[1]) or 'worker did not start')
            calls = [pool.submit(proc.communicate, 'go\n', timeout=left()) for proc in procs]
            results = []
            for proc, call in zip(procs, calls):
                out, err = call.result(timeout=left())
                self.assertEqual(proc.returncode, 0, self._safe_stderr(err))
                results.append(json.loads(out))
            return results

    def test_only_one_body_fits_simultaneous_processes_and_no_restart_credit(self):
        self.create(10, len(_BODY))
        self.server.ready = threading.Barrier(2)
        self.assertCountEqual(self.read_pair_after_ready(), [_OK, {'error': 'response_limit'}])
        self.server.ready = None
        self.assertEqual(self.read(), _LIMIT)
        self.assertEqual(len(self.server.calls), 2)
        self.assertNotIn(b'never-save-this', self.file.read_bytes())

    @unittest.skipUnless(importlib.util.find_spec('mcp') and os.environ.get('PWB_TEST_MCP') == '1',
                         'optional MCP SDK test')
    def test_stdio_monitors_share_budget_and_restart_exhausted(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        self.create(10, len(_BODY))
        env = {k: v for k, v in os.environ.items() if k.startswith('WORKBENCH_TEST_OFFLINE_')
               or k in ('PYTHONPATH', 'TMPDIR')}
        params = StdioServerParameters(command=sys.executable, args=[
            '-B', '-m', 'proxy_workbench.mcp_status', '--budget-file', str(self.file),
            '--api-port', str(self.server.server_port)], env=env)

        async def calls(count):
            async with AsyncExitStack() as stack:
                clients = []
                for _ in range(count):
                    streams = await stack.enter_async_context(stdio_client(params))
                    client = await stack.enter_async_context(ClientSession(*streams))
                    await client.initialize()
                    clients.append(client)
                results = await asyncio.gather(*(c.call_tool('pool_status', {}) for c in clients))
                return [json.loads(r.content[0].text) for r in results]

        self.server.ready = threading.Barrier(2)
        self.assertCountEqual(asyncio.run(asyncio.wait_for(calls(2), 45)), [_OK, {'error': 'response_limit'}])
        self.server.ready = None
        self.assertEqual(asyncio.run(asyncio.wait_for(calls(1), 25)), [_LIMIT])
        self.assertEqual(len(self.server.calls), 2)

    def test_one_request_across_processes(self):
        self.create(1, 1000)
        self.assertCountEqual(self.read_pair_after_ready(), [_OK, _LIMIT])
        self.assertEqual(self.read(), _LIMIT)
        self.assertEqual(len(self.server.calls), 1)

    def test_rolling_window_and_no_override_or_reinitialization(self):
        self.create(1, len(_BODY) * 2)

        def view(at):
            return mcp_status.Monitor(api_port=self.server.server_port, budget_file=self.file, now=lambda: at)
        self.assertEqual(view(100).pool(), _OK)
        for args in (['--budget-file', str(self.file), '--per-minute', '2'],
                     ['--budget-file', str(self.file), '--max-bytes', '5000'],
                     ['--init-budget', str(self.file)], ['--init-budget', 'relative.db']):
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                mcp_status.main(args)
        self.assertEqual(view(99).pool(), {'error': 'unavailable'})
        self.assertEqual(view(159.9).pool(), _LIMIT)
        self.assertEqual(view(160).pool(), _OK)
        self.assertEqual(view(220).pool(), _LIMIT)
        self.assertEqual(len(self.server.calls), 2)

    def test_malformed_or_missing_file_never_falls_back_to_memory(self):
        self.create(2, 1000)
        view = mcp_status.Monitor(api_port=self.server.server_port, budget_file=self.file)
        self.assertEqual(view.pool(), _OK)
        with closing(sqlite3.connect(self.file)) as db, db:
            db.execute("UPDATE mcp_budget_v1 SET requests='broken'")
        before = self.file.read_bytes()
        self.assertEqual(view.pool(), {'error': 'unavailable'})
        with self.assertRaises(ValueError):
            mcp_status.Monitor(budget_file=self.file)
        self.assertEqual(self.file.read_bytes(), before)
        self.file.rename(self.file.with_suffix('.saved'))
        self.assertEqual(view.pool(), {'error': 'unavailable'})
        with self.assertRaises(ValueError):
            mcp_status.Monitor(budget_file=self.file)
        self.assertFalse(self.file.exists())
        self.assertEqual(len(self.server.calls), 1)

    def test_interrupted_body_already_charged(self):
        self.create(10, len(_BODY))
        view = mcp_status.Monitor(api_port=self.server.server_port, budget_file=self.file)
        with patch('http.client.HTTPResponse.read', side_effect=OSError):
            self.assertEqual(view.pool(), {'error': 'unavailable'})
        self.assertEqual(self.read(), _LIMIT)
        self.assertEqual(len(self.server.calls), 1)

    def test_failed_stream_parse_charges_bytes_read_and_releases_the_rest(self):
        self.create(10, len(_BODY) + len(b'invalid'))
        view = mcp_status.Monitor(api_port=self.server.server_port, budget_file=self.file, job_events=True)
        self.assertEqual(view.events('known'), {'error': 'invalid_response'})
        self.assertEqual(self.read(), _OK)
        self.assertEqual(view.pool(), _LIMIT)

    def test_only_counts_and_timestamps_saved(self):
        self.create(5, 1000)
        view = mcp_status.Monitor(api_port=self.server.server_port, budget_file=self.file)
        self.server.response = 200, b'{"state":"running","targets":["private.test"]}'
        self.assertEqual(view.job('private-job'), {'state': 'running'})
        raw = self.file.read_bytes()
        for marker in (b'private-job', b'private.test', b'scope-fixture', b'127.0.0.1'):
            self.assertNotIn(marker, raw)
        if os.name == 'posix':
            self.assertEqual(self.file.stat().st_mode & 0o077, 0)

    def test_failed_initialize_removes_orphan_file(self):
        from proxy_workbench.integrations.mcp import budget as mcp_budget
        target = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'orphan.sqlite3'
        with patch.object(mcp_budget, '_connect', side_effect=sqlite3.OperationalError('disk full')):
            with self.assertRaises(ValueError):
                mcp_budget.initialize(target)
        self.assertFalse(target.exists())
        mcp_budget.initialize(target, per_minute=5, max_bytes=1000)
        self.assertTrue(target.is_file())
