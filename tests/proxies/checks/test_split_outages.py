"""A streaming CLI run keeps outage evidence across immutable job batches."""
import asyncio
from contextlib import asynccontextmanager, closing, redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.proxies.checks import engine as p


class SplitOutages(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.conn = self.enterContext(closing(p.open_db(self.home / db.DB_FILENAME)))
        self.addrs = [f'http://192.0.2.{i}:8080' for i in range(1, 7)]
        self.enterContext(patch.object(p, 'normalize', p.normalize_custom))

    def exercise(self, statuses, code):
        plans = [p.SourcePlan('list-' + str(i), 'https://source.invalid/' + str(i))
                 for i in range(len(statuses))]
        events = [asyncio.Event() for _ in plans]
        calls = []

        @asynccontextmanager
        async def feed(client, url, *args, **kwargs):
            i = int(url.rpartition('/')[2])
            if i:
                await asyncio.wait_for(events[i - 1].wait(), 4)
            body = (self.addrs[i] + '\n').encode()
            yield httpx.Response(200, content=body, request=httpx.Request('GET', url))

        def client(proxy, config):
            async def reply(request):
                calls.append(proxy)
                i = self.addrs.index(proxy)
                events[i].set()
                return httpx.Response(statuses[i], content=b'healthy')
            return httpx.AsyncClient(transport=httpx.MockTransport(reply), trust_env=False)

        output = io.StringIO()
        path = self.home / 'progress.json'
        with patch.object(p, 'proxy_client', client), patch.object(p, 'resolve_collect_sources', return_value=plans), \
                patch.object(p, '_source_stream', feed), redirect_stdout(output), redirect_stderr(output):
            actual = __main__.main(['run', '--check-as-collected', '--data', str(self.home),
                                    '--url', 'https://service.invalid/health', '--attempts', '1',
                                    '--workers', '1', '--prefilter', '0', '--rate', '0', '--recheck',
                                    '--progress-file', str(path)])
        self.assertEqual(actual, code, output.getvalue())
        report = json.loads(path.read_text())
        self.assertEqual(calls, self.addrs[:len(statuses)])
        self.assertEqual(report['check_batches'], len(statuses))
        self.assertEqual(report['requests'], len(calls))
        self.assertFalse(list(self.conn.execute('PRAGMA foreign_key_check')))
        self.assertFalse(list(self.conn.execute("SELECT id FROM job WHERE state IN ('running','paused','queued')")))
        return report

    def test_outage_preserves_every_previous_batch(self):
        report = self.exercise([503, 503, 503], 1)
        self.assertEqual((report['stop_reason'], report['checked'], report['pending']),
                         ('TARGET_UNAVAILABLE', 0, 3))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM observations').fetchone()[0], 0)
        self.assertEqual(self.conn.execute("SELECT count(*) FROM job_item WHERE state='pending'").fetchone()[0], 3)

    def test_success_and_end_of_input_settle_isolated_failures_in_their_own_jobs(self):
        report = self.exercise([503, 503, 200, 503, 503], 0)
        self.assertEqual((report['checked'], report['passed'], report['pending']), (5, 1, 0))
        self.assertEqual(self.conn.execute(
            "SELECT count(DISTINCT j.job_id) FROM job_item j JOIN observations o ON o.job_id=j.job_id "
            "AND o.id=j.observation_id AND j.endpoint_id=o.endpoint_id WHERE j.state='done'").fetchone()[0], 5)
