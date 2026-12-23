"""Loopback-only tests for parallel multi-server comparison and selection."""
from __future__ import annotations

import json
import os
from pathlib import Path
import socketserver
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from proxy_workbench.network.dns import lab
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.network.dns.test_dns_lab import RECORDS, ROOT, SECRETS, case, cases
from tests.network.dns.test_dns_lab_encrypted import SecureHandler


class DnsServersTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)

    def zone(self, records=None, **options):
        return self.enterContext(lab.LoopbackZone(RECORDS if records is None else records, **options))

    def _assert_private(self, payload, ports=(), extra=()):
        for marker in (*SECRETS, *extra):
            self.assertNotIn(marker, payload)
        for port in ports:
            if port >= 1000:
                self.assertNotIn(str(port).encode(), payload)

    def _encrypted_server(self, directory, leaf, zone, *, doh=False):
        chain = directory / 'server.pem'
        key = directory / 'server.key'
        chain.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(chain, key)
        server = self.enterContext(socketserver.TCPServer((lab.HOST, 0), SecureHandler))
        server.address = f'{lab.HOST}:{server.server_address[1]}'
        server.port = server.server_address[1]
        server.context, server.zone, server.doh = context, zone, doh
        server.received, server.http, server.override = [], [], None
        server.stall, server.release = False, threading.Event()
        thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.release.set)
        return server

    def test_selects_best_server_by_correctness_failures_and_coverage(self):
        z1 = self.zone()
        wrong_records = dict(RECORDS, **{'a.lab.test': {'A': ['192.0.2.99']}})
        z2 = self.zone(records=wrong_records)
        z3 = self.zone(faults={'a.lab.test': {'servfail'}, 'v6.lab.invalid': {'drop'}})
        document = cases(case(), case('v6.lab.invalid', 'AAAA', ['2001:db8::10']))

        report = lab.compare_servers(
            [f'{lab.HOST}:{z1.port}', f'{lab.HOST}:{z2.port}', f'{lab.HOST}:{z3.port}'],
            document, transport='udp', rounds=2, timeout=0.15, qps=50,
        )
        self._assert_private(json.dumps(report).encode(), ports=(z1.port, z2.port, z3.port))

        self.assertEqual(report['version'], 1)
        self.assertEqual(report['mode'], 'servers')
        self.assertEqual(report['transport'], 'udp')
        self.assertEqual(report['verdict'], 'fail')
        self.assertEqual(report['summary']['servers'], 3)
        self.assertEqual(report['summary']['queries'], 12)

        sel = report['selection']
        self.assertEqual(sel['status'], 'selected')
        self.assertEqual(sel['best_server'], 'server_1')
        self.assertEqual(sel['decided_by'], 'correctness_and_coverage')
        self.assertEqual([item['server'] for item in sel['ranking']], ['server_1', 'server_2', 'server_3'])

        s1 = report['servers']['server_1']['summary']
        s2 = report['servers']['server_2']['summary']
        s3 = report['servers']['server_3']['summary']
        self.assertEqual(s1['coverage']['cases_covered'], 2)
        self.assertEqual(s1['coverage']['coverage_rate'], 1.0)
        self.assertEqual(s2['coverage']['cases_covered'], 1)
        self.assertEqual(s2['coverage']['uncovered_cases'], [0])
        self.assertEqual(s2['mismatched'], 2)
        self.assertEqual(sel['ranking'][1]['common_latency_ms']['samples'], 0)
        self.assertEqual(sel['ranking'][1]['matched_latency_ms']['samples'], 2)
        self.assertEqual(s3['coverage']['cases_covered'], 0)
        self.assertEqual(s3['coverage']['uncovered_cases'], [0, 1])
        self.assertEqual(s3['timeouts'], 2)

    def test_selects_fastest_p95_among_healthy_servers(self):
        fast = self.zone()
        slow = self.zone(faults={'a.lab.test': {'delay'}, 'v6.lab.invalid': {'delay'}}, delay=0.04)
        document = cases(case(), case('v6.lab.invalid', 'AAAA', ['2001:db8::10']))

        report = lab.compare_servers(
            [f'{lab.HOST}:{slow.port}', f'{lab.HOST}:{fast.port}'],
            document, transport='udp', rounds=2, timeout=1.0, qps=50,
        )
        self.assertEqual(report['verdict'], 'pass')
        sel = report['selection']
        self.assertEqual(sel['status'], 'selected')
        self.assertEqual(sel['best_server'], 'server_2')
        self.assertEqual(sel['decided_by'], 'p95_latency')
        self.assertEqual([item['server'] for item in sel['ranking']], ['server_2', 'server_1'])

    def test_tie_no_eligible_and_insufficient_data_states(self):
        z1, z2 = self.zone(), self.zone()
        two_cases = cases(case(), case('v6.lab.invalid', 'AAAA', ['2001:db8::10']))

        # Keep equal timings independent of OS thread scheduling.
        with patch.object(lab.time, 'perf_counter', return_value=0):
            tied = lab.compare_servers(
                [f'{lab.HOST}:{z1.port}', f'{lab.HOST}:{z2.port}'],
                two_cases, transport='udp', rounds=2, timeout=1.0, qps=50,
            )
        self.assertEqual(tied['verdict'], 'pass')
        self.assertEqual(tied['selection']['status'], 'tie')
        self.assertIsNone(tied['selection']['best_server'])
        self.assertEqual(tied['selection']['tied_servers'], ['server_1', 'server_2'])

        single = lab.compare_servers(
            [f'{lab.HOST}:{z1.port}', f'{lab.HOST}:{z2.port}'],
            cases(case()), transport='udp', rounds=1, timeout=1.0, qps=50,
        )
        self.assertEqual(single['selection']['status'], 'insufficient_data')
        self.assertIsNone(single['selection']['best_server'])
        self.assertIn('insufficient_common_samples', single['selection']['reasons'])

        bad1 = self.zone(faults={'a.lab.test': {'servfail'}})
        bad2 = self.zone(faults={'a.lab.test': {'servfail'}, 'v6.lab.invalid': {'servfail'}})
        none = lab.compare_servers(
            [f'{lab.HOST}:{bad2.port}', f'{lab.HOST}:{bad1.port}'],
            two_cases, transport='udp', rounds=1, timeout=1.0, qps=50,
        )
        self.assertEqual(none['verdict'], 'fail')
        self.assertEqual(none['selection']['status'], 'no_eligible_server')
        self.assertIsNone(none['selection']['best_server'])
        self.assertEqual([item['server'] for item in none['selection']['ranking']], ['server_2', 'server_1'])

    def test_pacer_spaces_starts_after_late_wakeup_and_rechecks_deadline(self):
        with patch.object(lab, 'time') as clock:
            clock.monotonic.side_effect = [0, 0, 1.5, 1.5, 2, 2, 3.5]
            pace = lab._Pacer(qps=2, deadline=3)
            self.assertTrue(pace())
            self.assertTrue(pace())  # woke at 1.5 instead of 0.5
            self.assertTrue(pace())  # must still wait until 2
            self.assertFalse(pace())  # woke after deadline
            self.assertEqual([call.args[0] for call in clock.sleep.call_args_list], [0.5] * 3)

    def test_partial_round_is_ineligible_and_latency_uses_common_queries(self):
        good, intermittent = self.zone(), self.zone()
        bad = lab.LoopbackZone(RECORDS, faults={'a.lab.test': {'servfail'}})
        original = intermittent.answer

        def alternate(data, transport):
            return (original if intermittent.queries['tcp'] == 1 else bad.answer)(data, transport)

        with patch.object(intermittent, 'answer', alternate):
            report = lab.compare_servers(
                [f'{lab.HOST}:{zone.port}' for zone in (intermittent, good)],
                cases(case()), transport='tcp', rounds=2, qps=50,
            )
        selection = report['selection']
        self.assertEqual(selection['eligible_servers'], ['server_2'])
        self.assertEqual(selection['best_server'], 'server_2')
        first = report['servers']['server_1']['summary']
        self.assertEqual(first['coverage']['cases_any_match'], 1)
        self.assertEqual(first['coverage']['cases_covered'], 0)
        self.assertEqual(first['paired_latency_ms']['samples'], 1)
        self.assertEqual(selection['common_samples'], 2)

    def test_global_budget_blocks_selection_even_with_one_perfect_server(self):
        zones = [self.zone(), self.zone()]
        with patch.object(lab, 'RUN_BUDGET_S', 0.5):
            report = lab.compare_servers(
                [f'{lab.HOST}:{zone.port}' for zone in zones], cases(case()), qps=1,
            )
        self.assertEqual(report['summary']['sent'], 1)
        self.assertEqual(report['summary']['matched'], 1)
        self.assertEqual(report['selection']['status'], 'insufficient_data')
        self.assertIsNone(report['selection']['best_server'])

    def test_parallel_execution_and_global_limits(self):
        slow1, slow2 = self.zone(), self.zone()
        two_cases = cases(case(), case('v6.lab.invalid', 'AAAA', ['2001:db8::10']))
        # Require both servers to receive their first query before either
        # responds. Wall time alone is unreliable on shared CI runners.
        arrived = threading.Barrier(2)
        def synchronized(answer):
            first = True
            def handle(data, transport):
                nonlocal first
                if first:
                    first = False
                    try:
                        arrived.wait(timeout=2)
                    except threading.BrokenBarrierError:
                        return None
                return answer(data, transport)
            return handle

        with (patch.object(slow1, 'answer', synchronized(slow1.answer)),
              patch.object(slow2, 'answer', synchronized(slow2.answer))):
            parallel = lab.compare_servers(
                [f'{lab.HOST}:{slow1.port}', f'{lab.HOST}:{slow2.port}'],
                two_cases, transport='udp', rounds=1, timeout=3.0, qps=50,
            )
        self.assertFalse(arrived.broken)
        self.assertEqual(parallel['verdict'], 'pass')

        fast1 = self.zone()
        fast2 = self.zone()
        four_cases = cases(
            case(), case('v6.lab.invalid', 'AAAA', ['2001:db8::10']),
            case('a.lab.test', 'AAAA', []), case('absent.lab.test', 'A', None, 'NXDOMAIN'),
        )
        started = time.monotonic()
        paced = lab.compare_servers(
            [f'{lab.HOST}:{fast1.port}', f'{lab.HOST}:{fast2.port}'],
            four_cases, transport='udp', rounds=2, timeout=1.0, qps=40.0,
        )
        elapsed = time.monotonic() - started
        self.assertEqual(paced['verdict'], 'pass')
        # 16 total queries under one global 40 QPS limiter need >= 15/40 = 0.375s.
        self.assertGreaterEqual(elapsed, 0.30)

        six_cases = cases(
            case(), case('v6.lab.invalid', 'AAAA', ['2001:db8::10']),
            case('a.lab.test', 'AAAA', []), case('absent.lab.test', 'A', None, 'NXDOMAIN'),
            case('missing.lab.invalid', 'AAAA', None, 'NXDOMAIN'),
            case('v6.lab.invalid', 'A', []),
        )
        too_many = lab.compare_servers(
            [f'{lab.HOST}:{fast1.port}', f'{lab.HOST}:{fast2.port}'],
            six_cases, transport='udp', rounds=18, timeout=1.0, qps=50,
        )
        self.assertEqual(too_many, {'version': 1, 'verdict': 'invalid_input', 'reason': 'too_many_queries'})

        with patch.object(lab, 'RUN_BUDGET_S', 0.12):
            budget = lab.compare_servers(
                [f'{lab.HOST}:{slow1.port}', f'{lab.HOST}:{slow2.port}'],
                two_cases, transport='udp', rounds=2, timeout=1.0, qps=50,
            )
        self.assertEqual(budget['verdict'], 'fail')
        self.assertEqual(budget['selection']['status'], 'insufficient_data')
        self.assertIn('budget_exhausted', budget['selection']['reasons'])
        for report in budget['servers'].values():
            summary = report['summary']
            self.assertEqual(summary['coverage']['attempt_coverage_rate'], summary['sent'] / 4)

    def test_auto_fallback_and_encrypted_transports(self):
        z1 = self.zone()
        z2 = self.zone()
        wide_cases = cases(
            case(),
            case('wide.lab.test', 'AAAA', RECORDS['wide.lab.test']['AAAA']),
        )
        auto_report = lab.compare_servers(
            [f'{lab.HOST}:{z1.port}', f'{lab.HOST}:{z2.port}'],
            wide_cases, transport='auto', rounds=1, timeout=1.0, qps=50,
        )
        self.assertEqual(auto_report['verdict'], 'pass')
        self.assertEqual(auto_report['servers']['server_1']['summary']['tcp_fallbacks'], 1)
        self.assertEqual(auto_report['servers']['server_1']['summary']['sent'], 3)
        self.assertEqual(set(auto_report['selection']['eligible_servers']), {'server_1', 'server_2'})

        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        ca = issue('Synthetic private CA')
        ca_file = directory / 'test-only.pem'
        ca_file.write_bytes(pem(ca))
        leaf = issue('Synthetic local server', ca, is_ca=False)

        for transport, is_doh in (('dot', False), ('doh', True)):
            with self.subTest(transport=transport):
                s1 = self._encrypted_server(directory, leaf, z1, doh=is_doh)
                s2 = self._encrypted_server(directory, leaf, z2, doh=is_doh)
                res = lab.compare_servers(
                    [s1.address, s2.address],
                    cases(case(), case('v6.lab.invalid', 'AAAA', ['2001:db8::10'])),
                    transport=transport, ca_file=ca_file, rounds=1, timeout=1.0, qps=50,
                )
                self._assert_private(
                    json.dumps(res).encode(),
                    ports=(s1.port, s2.port),
                    extra=(b'test-only.pem', str(directory).encode()),
                )
                self.assertEqual(res['verdict'], 'pass')
                self.assertEqual(res['transport'], transport)
                self.assertEqual(len(s1.received), 2)
                self.assertEqual(len(s2.received), 2)

        missing_ca = lab.compare_servers(
            [f'{lab.HOST}:{z1.port}', f'{lab.HOST}:{z2.port}'],
            cases(case()), transport='dot', ca_file=None,
        )
        self.assertEqual(missing_ca, {'version': 1, 'verdict': 'invalid_input', 'reason': 'invalid_ca'})

        extra_ca = lab.compare_servers(
            [f'{lab.HOST}:{z1.port}', f'{lab.HOST}:{z2.port}'],
            cases(case()), transport='udp', ca_file=ca_file,
        )
        self.assertEqual(extra_ca, {'version': 1, 'verdict': 'invalid_input', 'reason': 'invalid_option'})

    def test_validation_and_cli_round_trip(self):
        z1 = self.zone()
        z2 = self.zone(faults={'a.lab.test': {'servfail'}})
        doc = cases(case(), case('v6.lab.invalid', 'AAAA', ['2001:db8::10']))

        self.assertEqual(
            lab.compare_servers([f'{lab.HOST}:{z1.port}'], doc)['reason'],
            'invalid_servers',
        )
        self.assertEqual(
            lab.compare_servers([f'{lab.HOST}:{5300 + i}' for i in range(9)], doc)['reason'],
            'too_many_servers',
        )
        self.assertEqual(
            lab.compare_servers([f'{lab.HOST}:{z1.port}', f'{lab.HOST}:{z1.port}'], doc)['reason'],
            'duplicate_server',
        )
        self.assertEqual(
            lab.compare_servers([f'{lab.HOST}:{z1.port}', 'localhost:53'], doc)['reason'],
            'invalid_server',
        )
        self.assertEqual(
            lab.compare_servers([f'{lab.HOST}:{z1.port}', f'{lab.HOST}:{z2.port}'], doc, transport='quic')['reason'],
            'invalid_transport',
        )

        env = dict(os.environ, HTTPS_PROXY='http://proxy.invalid:8080', NO_PROXY='')
        out_dir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        z_ok = self.zone()
        for module in (('proxy_workbench.network.dns.lab',), ('proxy_workbench', 'dns-lab')):
            def run(other, status, *options):
                res = subprocess.run(
                    [sys.executable, '-B', '-m', *module, 'servers',
                     '--server', f'{lab.HOST}:{z1.port}', '--server', f'{lab.HOST}:{other.port}',
                     '--cases', '-', '--transport', 'udp', *options],
                    input=json.dumps(doc).encode(), cwd=ROOT, timeout=15, capture_output=True, env=env,
                )
                self.assertEqual((res.returncode, res.stderr), (status, b''))
                self._assert_private(res.stdout, ports=(z1.port, other.port), extra=(str(out_dir).encode(),))
                return res.stdout

            with self.subTest(module=module):
                self.assertEqual(json.loads(run(z1, 2))['reason'], 'duplicate_server')
                out_file = out_dir / (module[0] + '.json')
                self.assertEqual(run(z_ok, 0, '--output', str(out_file)), b'')
                self.assertTrue(out_file.is_file() and not out_file.is_symlink())
                if os.name == 'posix':
                    self.assertEqual(out_file.stat().st_mode & 0o777, 0o600)
                saved = out_file.read_bytes()
                self._assert_private(saved, ports=(z1.port, z_ok.port), extra=(str(out_dir).encode(),))
                self.assertEqual(json.loads(saved)['verdict'], 'pass')
                self.assertEqual(json.loads(saved)['mode'], 'servers')
                failed = json.loads(run(z2, 1))
                self.assertEqual(failed['verdict'], 'fail')
                self.assertEqual(failed['selection']['best_server'], 'server_1')


if __name__ == '__main__':
    unittest.main()
