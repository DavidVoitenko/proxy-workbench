"""Loopback-only comparison, including real TLS handshakes with disposable certificates."""
from __future__ import annotations

import json
import os
from pathlib import Path
import socket
import socketserver
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench import dns_lab as lab
from tests.offline_guard import offline_network
from tests.test_ca_integration import service_cert
from tests.test_corporate_ca import issue, pem, private_key
from tests.test_dns_lab import RECORDS, ROOT, SECRETS, case, cases


class SecureHandler(socketserver.BaseRequestHandler):
    def handle(self):
        server = self.server
        self.request.settimeout(2)
        try:
            with server.context.wrap_socket(self.request, server_side=True) as sock, sock.makefile('rb') as stream:
                if server.doh:
                    line = stream.readline()
                    headers = {}
                    while field := stream.readline().strip():
                        key, _, value = field.partition(b':')
                        headers[key.lower()] = value.strip()
                    server.http.append((line, headers))
                    size = int(headers[b'content-length'])
                else:
                    size, = struct.unpack('!H', stream.read(2))
                query = stream.read(size)
                server.received.append(lab.parse_message(query))
                response = server.zone.answer(query, 'tcp')
                if server.stall:
                    server.release.wait(2)
                    return
                if server.override:
                    sock.sendall(server.override)
                elif server.doh:
                    sock.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: application/dns-message\r\n'
                                 + f'Content-Length: {len(response)}\r\n\r\n'.encode() + response)
                else:
                    sock.sendall(struct.pack('!H', len(response)) + response)
        except OSError:
            pass  # The client rejected a certificate or closed on its deadline.


class EncryptedComparisonTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.ca = issue('Synthetic private CA')
        self.ca_file = self.directory / 'test-only.pem'
        self.ca_file.write_bytes(pem(self.ca))
        self.trusted = issue('Synthetic local server', self.ca, is_ca=False)
        self.zone = self.enterContext(lab.LoopbackZone(RECORDS))
        self.plain = f'{lab.HOST}:{self.zone.port}'

    def serve(self, *, doh=False, leaf=None, zone=None):
        leaf = leaf or self.trusted
        chain = self.directory / 'server.pem'
        key = self.directory / 'server.key'
        chain.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(chain, key)
        server = self.enterContext(socketserver.TCPServer((lab.HOST, 0), SecureHandler))
        server.address = f'{lab.HOST}:{server.server_address[1]}'
        server.context, server.zone, server.doh = context, zone or self.zone, doh
        server.received, server.http, server.override = [], [], None
        server.stall, server.release = False, threading.Event()
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.release.set)
        return server

    def compare(self, dot, doh, document=None, **options):
        options.setdefault('qps', 50)
        report = lab.compare_lab(self.plain, document or cases(case()), dot=dot.address, doh=doh.address,
                                 ca_file=self.ca_file, **options)
        self.private(json.dumps(report).encode())
        return report

    def private(self, data):
        for marker in (*SECRETS, b'private', b'Synthetic', b'test-only.pem', str(self.directory).encode()):
            self.assertNotIn(marker, data)

    def cli(self, dot, doh, document, status):
        env = dict(os.environ, HTTPS_PROXY='http://proxy.invalid:8080', NO_PROXY='')
        result = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'dns-lab', 'compare', '--server', self.plain,
             '--dot', dot.address, '--doh', doh.address, '--ca-file', str(self.ca_file), '--cases', '-', '--qps', '50'],
            input=json.dumps(document).encode(), cwd=ROOT, timeout=15, capture_output=True, env=env)
        self.private(result.stdout + result.stderr)
        self.assertEqual((result.returncode, result.stderr), (status, b''))
        return json.loads(result.stdout)

    def test_comparison_through_cli_same_questions_post_framing_and_no_recursion(self):
        dot, doh = self.serve(), self.serve(doh=True)
        document = cases(case(), case('v6.lab.invalid', 'AAAA', ['2001:db8::10']),
                         case('a.lab.test', 'AAAA', []), case('absent.lab.test', 'A', None, 'NXDOMAIN'))
        report = self.cli(dot, doh, document, 0)
        self.assertEqual(report['verdict'], 'pass')
        self.assertEqual(report['summary'], dict(queries=16, sent=16, matched=16, mismatched=0, failed=0, missing=0))
        self.assertEqual(self.zone.queries, {'udp': 4, 'tcp': 4})
        self.assertEqual(set(report['transports']), {'udp', 'tcp', 'dot', 'doh'})
        for result in report['transports'].values():
            self.assertEqual(result['summary']['latency_ms']['samples'], 4)
            self.assertEqual(result['summary']['paired_latency_ms'], result['summary']['latency_ms'])
            self.assertEqual(result['summary']['outcomes'], {'match': 4})
            self.assertEqual([row['index'] for row in result['cases']], [0, 1, 2, 3])
        for server in (dot, doh):
            self.assertEqual([m.flags for m in server.received], [0] * 4)
            self.assertEqual([m.question for m in server.received],
                             [(c.name, lab.TYPES[c.qtype], 1) for c in lab.load_cases(document)])
        for line, headers in doh.http:
            self.assertEqual(line, b'POST /dns-query HTTP/1.1\r\n')
            self.assertEqual(headers[b'host'], doh.address.encode())
            self.assertEqual(headers[b'content-type'], b'application/dns-message')
            self.assertEqual(headers[b'accept'], b'application/dns-message')
            self.assertFalse(headers.keys() & {b'cookie', b'authorization', b'proxy-authorization'})

    def test_untrusted_self_signed_and_trusted_wrong_san_both_fail_before_dns(self):
        dot = self.serve(leaf=issue('Untrusted synthetic server', is_ca=False))
        doh = self.serve(doh=True, leaf=service_cert(self.ca))  # trusted root, only DNS SANs
        report = self.cli(dot, doh, cases(case()), 1)
        self.assertEqual(report['summary']['missing'], 2)
        self.assertEqual(report['summary']['mismatched'], 0)
        for result in report['transports'].values():
            self.assertEqual(result['summary']['paired_latency_ms']['samples'], 0)
        for name in ('dot', 'doh'):
            result = report['transports'][name]
            self.assertEqual(result['summary']['outcomes'], {'certificate_error': 1})
            self.assertEqual(result['summary']['latency_ms']['samples'], 0)
        self.assertEqual((dot.received, doh.received, doh.http), ([], [], []))
        self.assertEqual(self.zone.queries, {'udp': 1, 'tcp': 1})

    def test_mismatch_and_absent_answers_separate_from_plain_udp_truncation(self):
        changed = lab.LoopbackZone(dict(RECORDS, **{'a.lab.test': {'A': ['192.0.2.90']}}))
        refused = lab.LoopbackZone(RECORDS, faults={'a.lab.test': {'servfail'}})
        dot, doh = self.serve(zone=changed), self.serve(doh=True, zone=refused)
        wide = case('wide.lab.test', 'AAAA', RECORDS['wide.lab.test']['AAAA'])
        good = case('v6.lab.invalid', 'AAAA', ['2001:db8::10'])
        report = self.compare(dot, doh, cases(case(), wide, good), rounds=2)
        self.assertEqual(report['verdict'], 'fail')
        self.assertEqual(report['summary'], dict(queries=24, sent=24, matched=18, mismatched=4, missing=2, failed=6))
        self.assertEqual(self.zone.queries, {'udp': 6, 'tcp': 6})
        results = report['transports']
        for result in results.values():
            self.assertEqual(result['summary']['paired_latency_ms']['samples'], 2)
        self.assertEqual(results['udp']['cases'][1]['outcomes'], {'truncated': 2})
        self.assertEqual(results['tcp']['summary']['matched'], 6)
        self.assertEqual(results['dot']['cases'][0]['outcomes'], {'answer_mismatch': 2})
        self.assertEqual(results['doh']['cases'][0]['outcomes'], {'rcode_mismatch': 2})
        self.assertEqual(results['doh']['cases'][0]['observed_rcodes'], {'SERVFAIL': 2})

    def test_invalid_framing_redirect_and_oversized_doh_never_follow_or_retry(self):
        dot, doh = self.serve(), self.serve(doh=True)
        dot.override = struct.pack('!H', lab.TCP_LIMIT + 1)
        ok = b'HTTP/1.1 200 OK\r\nContent-Type: application/dns-message\r\n'
        for response, code in (
            (b'HTTP/1.1 302 Found\r\nLocation: https://redirect.invalid/private\r\n\r\n', 'http_status'),
            (b'HTTP/1.0 200 OK\r\nContent-Type: text/html\r\nContent-Length: 0\r\n\r\n', 'http_media_type'),
            (ok + b'Content-Length: 4097\r\n\r\n', 'oversized'),
            (ok + b'Content-Length: 50\r\n\r\nprivate', 'malformed'),
            (ok + b'Content-Length: 12\r\nContent-Length: 12\r\n\r\n', 'http_framing'),
            (ok + b'Transfer-Encoding: chunked\r\n\r\n', 'http_framing'),
            (ok + b'Content-Encoding: gzip\r\nContent-Length: 12\r\n\r\n', 'http_framing'),
            (ok + b'X: ' + b'x' * lab.HTTP_HEAD_LIMIT, 'oversized'),
        ):
            with self.subTest(code=code):
                doh.override = response
                before = len(doh.received)
                report = self.compare(dot, doh)
                self.assertEqual(report['transports']['doh']['summary']['outcomes'], {code: 1})
                self.assertEqual(report['transports']['dot']['summary']['outcomes'], {'oversized': 1})
                self.assertEqual(len(doh.received), before + 1)
                self.assertEqual(report['summary']['missing'], 2)

    def test_limits_apply_across_all_transports_and_before_any_socket(self):
        values = dict(server=self.plain, cases=cases(case()), dot=self.plain, doh=self.plain, ca_file=self.ca_file)
        with patch.object(socket, 'socket', side_effect=AssertionError('unexpected network')):
            for patch_values, code in (
                (dict(dot='localhost:853'), 'invalid_server'),
                (dict(doh='https://127.0.0.1:8888/dns-query'), 'invalid_server'),
                (dict(doh='127.0.0.1:６５'), 'invalid_server'),
                (dict(cases=cases(case('unapproved.example'))), 'invalid_case_name'),
                (dict(cases=(lab.Case('unapproved.example', 'A', 'NOERROR', frozenset()),)), 'invalid_case_name'),
                (dict(cases=cases(case(qtype=[]))), 'invalid_case_type'),
                (dict(cases=cases(*[case()] * 26), rounds=2), 'too_many_queries'),
                (dict(timeout=6), 'invalid_timeout'),
                (dict(qps=51), 'invalid_qps'),
                (dict(ca_file=self.directory / 'absent.pem'), 'invalid_ca'),
            ):
                with self.subTest(code=code):
                    self.assertEqual(lab.compare_lab(**dict(values, **patch_values))['reason'], code)
            self.ca_file.write_bytes(pem(self.trusted))
            self.assertEqual(lab.compare_lab(**values)['reason'], 'invalid_ca')
            self.ca_file.write_bytes(pem(self.ca) + private_key(self.ca))
            self.assertEqual(lab.compare_lab(**values)['reason'], 'invalid_ca')
            self.assertEqual(lab.run_lab(self.plain, (lab.Case('bad.example', 'A', 'NOERROR', frozenset()),))
                             ['reason'], 'invalid_case_name')
        self.assertEqual(self.zone.queries, {'udp': 0, 'tcp': 0})

    def test_single_deadline_prevents_sending_after_tls_stall(self):
        dot, doh = self.serve(), self.serve(doh=True)
        dot.stall = True
        started = time.monotonic()
        with patch.object(lab, 'RUN_BUDGET_S', 0.5):
            report = self.compare(dot, doh, rounds=2, timeout=3)
        self.assertLess(time.monotonic() - started, 2)
        self.assertEqual(report['summary']['sent'], 3)
        self.assertEqual(report['summary']['missing'], 6)
        self.assertEqual(report['transports']['dot']['summary']['outcomes'], {'budget_exhausted': 2})
        self.assertEqual(report['transports']['doh']['summary']['sent'], 0)
        self.assertEqual(len(dot.received), 1)
        self.assertEqual(len(doh.received), 0)
