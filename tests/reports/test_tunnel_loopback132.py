"""Measure non-forwarding loopback refusals and explain the actual direct CLI output."""
from contextlib import contextmanager
import json
from pathlib import Path
import socketserver
import subprocess
import sys
import tempfile
import threading
import unittest

from proxy_workbench.reports import check_explanation as ce
from proxy_workbench.base import http_outcomes
from tests.support.offline_guard import offline_network
from tests.reports.test_check_explanation import ROOT

SECRET = 'fixture-hidden-value'


@contextmanager
def rejecting_proxy(protocol, status):
    """Reply on one local socket. Never forward, resolve a target or save a packet."""
    events = []

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(4)
            if protocol == 'http':
                if not self.rfile.readline(4096).startswith(b'CONNECT '):
                    return
                while self.rfile.readline(4096) not in (b'\r\n', b''):
                    pass
                self.wfile.write(f'HTTP/1.1 {status} {SECRET}\r\nX-Private: {SECRET}\r\nContent-Length: 0\r\n\r\n'.encode())
            else:
                if self.rfile.read(3) != b'\x05\x01\x00':
                    return
                self.wfile.write(b'\x05\x00')
                prefix = self.rfile.read(4)
                if prefix[:3] != b'\x05\x01\x00':
                    return
                size = self.rfile.read(1)[0] if prefix[3] == 3 else {1: 4, 4: 16}[prefix[3]]
                if len(self.rfile.read(size + 2)) != size + 2:
                    return
                self.wfile.write(bytes((5, status, 0, 1, 0, 0, 0, 0, 0, 0)))
            events.append(status)

    with socketserver.TCPServer(('127.0.0.1', 0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever, args=(.03,), daemon=True)
        thread.start()
        try:
            yield f'{protocol}://127.0.0.1:{server.server_address[1]}', events
        finally:
            server.shutdown()
            thread.join(5)


class DirectTunnelCheck(unittest.TestCase):
    def setUp(self):
        requests = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, requests, [])
        self.addCleanup(requests.collect_children)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = self.folder / 'fixture.json'
        self.config.write_text(json.dumps({'targets': [{'url': 'https://127.0.0.1:1/' + SECRET}]}), encoding='utf-8')

    def command(self, *args, data=None, expected=0):
        proc = subprocess.run([sys.executable, '-m', 'proxy_workbench', *args], input=data, capture_output=True,
                              text=True, encoding='utf-8', cwd=ROOT, timeout=30)
        self.assertEqual(proc.returncode, expected, proc.stderr)
        self.assertNotIn(SECRET, proc.stdout + proc.stderr)
        self.assertNotIn('X-Private', proc.stdout + proc.stderr)
        return proc.stdout

    def check(self, protocol, status):
        with rejecting_proxy(protocol, status) as (endpoint, events):
            direct = self.command('test', endpoint, '--allow-private-endpoints', '--config', str(self.config),
                                  '--data', str(self.folder), '--attempts', '1', '--rate', '0',
                                  '--workers', '1', '--json', expected=1)
        self.assertEqual(events, [status])
        report = json.loads(direct)
        item, = report['items']
        self.assertFalse(item['ok'])
        target, = item['targets']
        out = self.command('explain-check', '-', '--evidence', '--lang', 'ru', '--json', data=direct)
        self.assertNotIn('127.0.0.1', out)
        self.assertNotIn(endpoint, out)
        body = json.loads(out)
        self.assertEqual(body['source_format'], 'direct_test')
        trace, = body['evidence_report']['stage_trace']['attempts']
        self.assertIsNone(trace['target_scheme'])
        return target, trace, report

    def test_http_connect_status_survives_direct_json(self):
        target, trace, _ = self.check('http', 502)
        self.assertEqual(target['proxy_status'], 502)
        self.assertIsNone(target['status'])
        self.assertEqual(trace['handshake']['proxy_status'], 502)
        self.assertEqual(trace['response_origin'], 'proxy')
        self.assertIsNone(trace['handshake']['reply_byte'])

    def test_socks5_rep_survives_without_changing_transport_category(self):
        target, trace, report = self.check('socks5', 5)
        self.assertEqual(target['socks5_rep'], 5)
        self.assertEqual(target['code'], 'HANDSHAKE_ERROR')
        self.assertEqual(target['outcomes'], {'transport_error': 1})
        self.assertEqual(trace['handshake']['reply_byte'], 5)
        self.assertIn('socks5_rep', trace['stages'][2]['marks'])
        self.assertIn('REP=0x05', trace['handshake']['explanation'])
        self.assertIsNone(trace['handshake']['proxy_status'])
        self.assertEqual(ce.compare(report, report, include_evidence=True)['pairs_changed'], 0)
        self.assertNotIn('127.0.0.1', ce.render_html(report, include_evidence=True))

    def test_malformed_reply_does_not_invent_byte(self):
        target, trace, _ = self.check('socks5h', 255)
        self.assertNotIn('socks5_rep', target)
        self.assertIsNone(trace['handshake']['reply_byte'])

    def test_summary_cannot_lend_a_byte_or_accept_conflicting_statuses(self):
        target = dict(index=0, ok=False, attempts=1, code='HANDSHAKE_ERROR', stage='handshake', socks5_rep=5)
        for change in (dict(attempts=2), dict(status=200), dict(proxy_status=503), dict(socks5_rep=True),
                       dict(socks5_rep=0), dict(socks5_rep=255), dict(stage='target'), dict(code='AUTH_FAILED')):
            with self.subTest(change=change):
                item = dict(ok=False, proxy='socks5://127.0.0.1:1', state='failed', targets=[dict(target, **change)])
                report = dict(items=[item], unique=1, checked=1, pending=0)
                body = ce.explain(report, include_evidence=True)
                trace, = body['evidence_report']['stage_trace']['attempts']
                self.assertIsNone(trace['handshake']['reply_byte'])
                self.assertNotIn('REP=0x05', body['reason'])

    def test_only_exact_httpcore_reasons_and_unique_samples(self):
        failure = dict(ok=False, target=0, error_stage='handshake')
        message = 'Proxy Server could not connect: Connection refused.'
        for text in (message + SECRET, SECRET + message, 'Connection refused', message.lower(), ''):
            item = dict(failure)
            http_outcomes.record_socks5_refusal(item, text)
            self.assertEqual(item, failure)
        refusal = dict(failure, socks5_rep=5)
        self.assertEqual(http_outcomes.tunnel_fields([refusal, failure]), {})
        self.assertEqual(http_outcomes.tunnel_fields([dict(refusal, proxy_status=407)]), {})
        self.assertEqual(http_outcomes.tunnel_fields([dict(refusal, socks5_rep=True)]), {})
        with self.assertRaises(ce.ReportFormatError):
            ce.parse_report(b'{"items":[{}],"unique":2,"checked":2,"pending":0}')
