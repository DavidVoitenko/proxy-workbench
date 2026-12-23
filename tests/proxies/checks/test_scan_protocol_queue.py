"""The CLI's durable scan queue should match the protocol it actually checks."""
from contextlib import redirect_stderr, redirect_stdout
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
from tests.support.workbench_support import add_candidate


EXPECTED = {
    'http': ['http://a.invalid:8080', 'http://z.invalid:8080'],
    'https': ['https://a.invalid:443'],
    'socks4': ['socks4://s.invalid:1080'],
    'socks5': ['socks5://a.invalid:1080', 'socks5://z.invalid:1080', 'socks5h://b.invalid:1080'],
}


class ScanProtocolQueueTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(os.umask, os.umask(0o077))
        for owner, name in ((socket.socket, 'connect'), (socket.socket, 'connect_ex'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(owner, name, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.wb = self.enterContext(p.Workbench(self.home))
        self.store = self.wb.jobs()
        self.group = db.create_collection(self.wb.conn, 'Mixed')
        addresses = [address for group in EXPECTED.values() for address in group]
        for proxy in reversed(addresses):
            add_candidate(self.wb.conn, proxy, collection_id=self.group)
        add_candidate(self.wb.conn, 'socks5://outside.invalid:1080')
        self.wb.conn.commit()
        self.calls = []
        self.enterContext(patch.object(p, 'proxy_client', self.client))

    def client(self, proxy, config):
        def respond(request):
            self.calls.append(proxy)
            return httpx.Response(200, content=b'ok')

        return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)

    def test_scan_persists_only_the_matching_members_in_canonical_order(self):
        progress = self.home / 'progress.json'
        for protocol, expected in EXPECTED.items():
            with self.subTest(protocol=protocol):
                self.calls.clear()
                output = io.StringIO()
                with redirect_stdout(output), redirect_stderr(output):
                    code = __main__.main([
                        'scan', '--data', str(self.home), '--collection', self.group, '--protocol', protocol,
                        '--url', 'https://service.invalid/health', '--attempts', '1', '--workers', '1',
                        '--prefilter', '0', '--rate', '0', '--progress-file', str(progress)])
                self.assertEqual(code, 0, output.getvalue())
                self.assertCountEqual(self.calls, expected)
                report = json.loads(progress.read_bytes())
                size = len(expected)
                self.assertEqual((report['scope_candidates'], report['checked'], report['passed'],
                                  report['requests'], report['pending']), (size, size, size, size, 0))
                job, = [j for j in self.store.jobs() if j.scope.filters['protocol'] == protocol]
                self.assertEqual(job.state, 'succeeded')
                items = self.store.items(job.id)
                self.assertEqual([(i.endpoint_id, i.state) for i in items],
                                 [(db.endpoint_id(proxy), 'done') for proxy in expected])
                self.assertTrue(all(i.observation_id for i in items))
                counters = self.store.progress(job.id)
                self.assertEqual((counters.total, counters.finished, counters.unfinished), (size, size, 0))

    def test_other_protocol_does_not_change_the_paused_scan_identity(self):
        def start():
            return p.submit_scan_job(self.wb, self.wb.conn, 'check', profile='fixture', profile_revision=1,
                                     collection_id=self.group, candidates=None, continue_interrupted=True,
                                     filters={'protocol': 'socks5'})

        original = start()
        self.store.pause(original)
        add_candidate(self.wb.conn, 'http://new.invalid:8080', collection_id=self.group)
        self.assertEqual(start(), original)
        self.assertEqual(self.store.job(original).state, 'running')
        self.store.pause(original)
        extra = 'socks5h://extra.invalid:1080'
        add_candidate(self.wb.conn, extra, collection_id=self.group)
        changed = start()
        self.assertNotEqual(changed, original)
        self.assertEqual([item.endpoint_id for item in self.store.items(changed)],
                         [db.endpoint_id(proxy) for proxy in sorted([*EXPECTED['socks5'], extra])])
