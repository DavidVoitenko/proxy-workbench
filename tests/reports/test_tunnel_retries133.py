"""One direct test with multiple rounds, using only local non-forwarding responders."""
from contextlib import contextmanager
import json
import socketserver
import threading
import unittest

from proxy_workbench.reports import check_explanation as ce
from proxy_workbench.base import http_outcomes
from tests.reports import test_tunnel_loopback132 as single


@contextmanager
def responder(protocol):
    events = []
    end = threading.Event()

    class Reply(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(4)
            if protocol == 'socks5':
                if self.rfile.read(3) != b'\x05\x01\x00':
                    return
                self.wfile.write(b'\x05\x00')
                header = self.rfile.read(4)
                size = self.rfile.read(1)[0] if header[3] == 3 else {1: 4, 4: 16}[header[3]]
                if len(self.rfile.read(size + 2)) != size + 2:
                    return
                rep = (5, 0, 3)[len(events)]
                events.append(rep)
                self.wfile.write(bytes((5, rep, 0, 1, 0, 0, 0, 0, 0, 0)))
                if rep:
                    return
            method = self.rfile.readline(4096).partition(b' ')[0]
            while self.rfile.readline(4096) not in (b'\r\n', b''):
                pass
            if method == b'CONNECT':
                status = (502, None, 407)[events.count(200)]
                events.append(status)
                if status is None:
                    end.wait(3)
                    return
            elif method == b'GET':
                status = 200
                if protocol == 'http':
                    events.append(200)
            else:
                return
            self.wfile.write(f'HTTP/1.1 {status} {single.SECRET}\r\nContent-Length: 2\r\n'
                             f'X-Private: {single.SECRET}\r\nConnection: close\r\n\r\nok'.encode())

    with socketserver.ThreadingTCPServer(('127.0.0.1', 0), Reply) as server:
        thread = threading.Thread(target=server.serve_forever, args=(.03,), daemon=True)
        thread.start()
        try:
            yield f'{protocol}://127.0.0.1:{server.server_address[1]}', events
        finally:
            end.set()
            server.shutdown()
            thread.join(5)


class TunnelRetries(unittest.TestCase):
    setUp = single.DirectTunnelCheck.setUp
    command = single.DirectTunnelCheck.command

    def measure(self, protocol, targets):
        self.config.write_text(json.dumps({'targets': [
            {'url': f'{scheme}://127.0.0.1:1/{single.SECRET}'} for scheme in targets]}), encoding='utf-8')
        with responder(protocol) as (endpoint, events):
            direct = self.command('test', endpoint, '--allow-private-endpoints', '--config', str(self.config),
                                  '--data', str(self.folder), '--attempts', '3', '--no-fail-fast',
                                  '--timeout', '0.5', '--connect-timeout', '0.5', '--rate', '0',
                                  '--workers', '1', '--json', expected=1)
        result = self.command('explain-check', '-', '--evidence', '--lang', 'ru', '--json', data=direct)
        self.assertNotIn('127.0.0.1', result)
        self.assertNotIn('127.0.0.1', json.dumps(json.loads(direct)['items'][0]['attempt_details']))
        return events, json.loads(direct), json.loads(result)

    def test_interleaved_connect_refusals_timeout_and_successful_second_target(self):
        events, direct, body = self.measure('http', ('https', 'http'))
        self.assertEqual(events, [502, 200, None, 200, 407, 200])
        self.assertEqual([x['ok'] for x in body['target_results']], [False, True])
        self.assertEqual([x['recorded'] for x in body['target_results']], [3, 3])
        self.assertEqual((body['attempts_total'], body['attempts_passed']), (6, 3))
        entries = body['attempts']
        self.assertEqual([(x['target'], x['attempt']) for x in entries],
                         [(0, 1), (1, 1), (0, 2), (1, 2), (0, 3), (1, 3)])
        self.assertEqual([x['proxy_status'] for x in entries], [502, None, None, None, 407, None])
        self.assertEqual([x['status'] for x in entries], [None, 200, None, 200, None, 200])
        self.assertEqual(entries[2]['kind'], 'timeout')
        self.assertEqual(entries[2]['stages'][2]['status'], 'unknown')
        self.assertEqual(body['decisive_attempt'], 5)
        self.assertNotIn('proxy_status', direct['items'][0]['targets'][0])
        doc = ce.render_html(direct, attempt=5, lang='ru', include_evidence=True)
        self.assertIn('HTTP 407', doc)
        self.assertNotIn('HTTP 502', doc)
        self.assertIn('Цель 2', doc)
        self.assertNotIn(single.SECRET, doc)

    def test_socks5_rejections_do_not_migrate_to_success(self):
        events, data, body = self.measure('socks5', ('http',))
        self.assertEqual(events, [5, 0, 3])
        traces = body['evidence_report']['stage_trace']['attempts']
        self.assertEqual([t['handshake']['reply_byte'] for t in traces], [5, None, 3])
        self.assertEqual([t['result'] for t in traces], ['failed', 'passed', 'failed'])
        selected = ce.explain(data, attempt=2, include_evidence=True)
        self.assertEqual(selected['attempts'][0]['status'], 200)
        self.assertNotIn('socks5_rep', data['items'][0]['targets'][0])
        self.assertEqual(ce.compare(data, data, include_evidence=True)['pairs_changed'], 0)

    def test_partial_measurements_do_not_inherit_the_summary_or_imply_success(self):
        target = dict(index=0, ok=False, attempts=3, successes=1, total_ms=900, proxy_status=502)
        detail = dict(target=0, attempt=2, ok=False, error='ReadTimeout', error_code='TIMEOUT', error_stage='target')
        item = dict(ok=False, proxy='http://127.0.0.1:1', state='failed', targets=[target], attempt_details=[detail])
        saved = dict(items=[item], unique=1, checked=1, pending=0)
        body = ce.explain(saved, include_evidence=True)
        only, = body['attempts']
        self.assertEqual((only['attempt'], only['proxy_status'], only['total_ms']), (2, None, None))
        self.assertEqual(body['target_results'][0]['recorded'], 1)
        self.assertIn('missing_attempt_details', {m['code'] for m in body['evidence_report']['missing_evidence']})
        item['attempt_details'] = []
        self.assertEqual(ce.explain(saved)['attempts'], [])
        for details in ([detail, detail], [dict(detail, attempt=0)], [dict(detail, target=1)], [dict(detail, ok=1)]):
            item['attempt_details'] = details
            with self.assertRaises(ce.ReportFormatError):
                ce.explain(saved)

    def test_writer_projects_only_safe_tokens_and_bounded_numbers(self):
        marker = single.SECRET
        sample = dict(ok=False, target=0, attempt=1, status='407', ms=float('nan'), error=marker,
                      error_stage=marker, outcome=marker, body=marker, proxy_status=True, socks5_rep=999,
                      headers={'Authorization': marker}, reference=marker, detail=marker)
        self.assertEqual(http_outcomes.direct_attempt_details([sample]),
                         [dict(target=0, attempt=1, ok=False, ms=None)])
