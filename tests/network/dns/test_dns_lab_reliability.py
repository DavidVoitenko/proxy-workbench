"""Failure paths on a private IPv4 loopback zone and the public DNS CLI."""
import json
from pathlib import Path
import socket
import struct
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

from proxy_workbench.network.dns import lab
from tests.support.offline_guard import offline_network


def nodata(*names):
    # A truncated UDP answer with zero records must not count as a matching [].
    return {'version': 1, 'cases': [
        {'name': name, 'type': 'AAAA', 'addresses': []} for name in names
    ]}


class DnsReliabilityTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def assert_closed(self, zone):
        self.assertFalse(any(thread.is_alive() for thread in zone._threads))
        self.assertEqual((zone._udp.fileno(), zone._tcp.fileno()), (-1, -1))

    def assert_incomplete(self, row, outcome, fallback=True):
        self.assertEqual((row['attempts'], row['matched']), (1, 0))
        self.assertEqual(row['outcomes'], {outcome: 1})
        self.assertEqual(row['tcp_fallback_outcomes'], {outcome: 1} if fallback else {})
        self.assertEqual(row['observed_rcodes'], {})
        self.assertEqual(row['latency_ms'], dict(samples=0, min=None, max=None, median=None, p95=None))

    def test_udp_truncation_and_unavailable_tcp_cannot_confirm_nodata(self):
        name = 'refused.lab.test'
        with lab.LoopbackZone({name: {}}, faults={name: {'tc_udp'}}, tcp=False) as zone:
            report = lab.run_lab(f'127.0.0.1:{zone.port}', nodata(name), timeout=0.25, qps=50)
        self.assert_closed(zone)
        self.assertEqual(zone.queries, {'udp': 1, 'tcp': 0})
        self.assertEqual(report['verdict'], 'fail')
        summary = report['summary']
        self.assertEqual((summary['queries'], summary['sent'], summary['tcp_fallbacks']), (1, 2, 1))
        # A bound port without listen() can silently drop SYNs on macOS.
        outcome, = summary['outcomes']
        self.assertIn(outcome, ('unreachable', 'timeout'))
        self.assertEqual((summary['failed'], summary['matched']), (1, 0))
        self.assertEqual(summary['timeouts'], int(outcome == 'timeout'))
        self.assert_incomplete(report['cases'][0], outcome)

    def test_explicit_tcp_refusal_replaces_the_truncated_udp_rcode(self):
        name = 'denied.lab.test'
        with lab.LoopbackZone({name: {}}, faults={name: {'tc_udp', 'refuse_tcp'}}) as zone:
            report = lab.run_lab(f'127.0.0.1:{zone.port}', nodata(name), qps=50)
        self.assert_closed(zone)
        self.assertEqual(zone.queries, {'udp': 1, 'tcp': 1})
        self.assertEqual(report['verdict'], 'fail')
        row, = report['cases']
        self.assertEqual(row['observed_rcodes'], {'REFUSED': 1})
        self.assertEqual(row['tcp_fallback_outcomes'], {'rcode_mismatch': 1})
        self.assertEqual((row['matched'], row['latency_ms']['samples']), (0, 1))

    def test_cli_distinguishes_silence_stalled_body_and_eof_then_recovers(self):
        faults = {'silent.lab.test': {'tc_udp', 'drop_tcp'},
                  'stall.lab.test': {'tc_udp', 'stall_tcp'},
                  'short.lab.test': {'tc_udp', 'short_tcp'},
                  'ready.lab.test': {'tc_udp'}}
        with lab.LoopbackZone(dict.fromkeys(faults, {}), faults=faults) as zone:
            result = subprocess.run(
                [sys.executable, '-B', '-m', 'proxy_workbench', 'dns-lab', 'run',
                 '--server', f'127.0.0.1:{zone.port}', '--cases', '-', '--qps', '50', '--timeout', '0.2'],
                input=json.dumps(nodata(*faults)), text=True, capture_output=True, timeout=10,
                cwd=Path(__file__).resolve().parents[3],
            )
        self.assert_closed(zone)
        self.assertEqual((result.returncode, result.stderr), (1, ''))
        self.assertNotIn('lab.test', result.stdout)
        self.assertNotIn('127.0.0.1', result.stdout)
        report = json.loads(result.stdout)
        self.assertEqual(report['verdict'], 'fail')
        self.assertEqual(zone.queries, {'udp': 4, 'tcp': 4})
        summary = report['summary']
        self.assertEqual((summary['queries'], summary['sent'], summary['tcp_fallbacks']), (4, 8, 4))
        self.assertEqual(summary['outcomes'], {'timeout': 2, 'malformed': 1, 'match': 1})
        self.assertEqual((summary['timeouts'], summary['latency_ms']['samples']), (2, 1))
        for row, outcome in zip(report['cases'][:3], ('timeout', 'timeout', 'malformed'), strict=True):
            self.assert_incomplete(row, outcome)
        self.assertEqual(report['cases'][3]['tcp_fallback_outcomes'], {'match': 1})
        self.assertEqual(report['cases'][3]['observed_rcodes'], {'NOERROR': 1})

    def test_partial_frames_really_deliver_headers_and_stop_with_the_client_open(self):
        name = 'header.lab.test'
        query = lab.build_query(name, 'AAAA', 42)
        for fault in ('stall_tcp', 'short_tcp'):
            with self.subTest(fault=fault), socket.socket() as client:
                client.settimeout(1)
                with lab.LoopbackZone({name: {}}, faults={name: {fault}}) as zone:
                    client.connect(('127.0.0.1', zone.port))
                    client.sendall(struct.pack('!H', len(query)) + query)
                    with client.makefile('rb') as stream:
                        header = struct.unpack('!7H', stream.read(14))
                        self.assertEqual(header, (len(query), 42, 0x8400, 1, 0, 0, 0))
                        if fault == 'stall_tcp':
                            client.settimeout(0.1)
                            with self.assertRaises(TimeoutError):
                                stream.read(1)
                        else:
                            self.assertEqual(stream.read(1), b'')
                self.assert_closed(zone)

    def test_run_budget_applies_to_read_and_to_pacing_before_fallback(self):
        name = 'budget.lab.test'
        for transport, fault, counts in [('tcp', 'stall_tcp', {'udp': 0, 'tcp': 1}),
                                         ('auto', 'tc_udp', {'udp': 1, 'tcp': 0})]:
            with self.subTest(transport=transport), patch.object(lab, 'RUN_BUDGET_S', 0.2):
                start = time.monotonic()
                with lab.LoopbackZone({name: {}}, faults={name: {fault}}) as zone:
                    report = lab.run_lab(f'127.0.0.1:{zone.port}', nodata(name), transport=transport,
                                         timeout=3, qps=1)
                self.assert_closed(zone)
                self.assertLess(time.monotonic() - start, 1.5)
                self.assertEqual(zone.queries, counts)
                self.assertEqual(report['verdict'], 'fail')
                self.assertEqual((report['summary']['sent'], report['summary']['tcp_fallbacks']), (1, 0))
                self.assert_incomplete(report['cases'][0], 'budget_exhausted', fallback=False)
