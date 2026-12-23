"""Tests for dns_lab transport recommendation, case conditions and baseline regression."""
from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import socket
import socketserver
import ssl
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.network.dns import lab
from proxy_workbench.network.dns import lab_baseline as baseline_mod
from tests.support.offline_guard import offline_network
from tests.network.corporate.test_corporate_ca import issue, pem, private_key
from tests.network.dns.test_dns_lab import RECORDS, ROOT, SECRETS, case, cases


class _ThreadingSecureServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


class _BaselineSecureHandler(socketserver.BaseRequestHandler):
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
                if server.delays:
                    delay = server.delays.pop(0)
                    if delay > 0:
                        server.release.wait(delay)
                response = server.zone.answer(query, 'tcp')
                if server.stall or response is None:
                    server.release.wait(2)
                    return
                if server.override:
                    sock.sendall(server.override)
                elif server.doh:
                    sock.sendall(
                        b'HTTP/1.1 200 OK\r\nContent-Type: application/dns-message\r\n'
                        + f'Content-Length: {len(response)}\r\n\r\n'.encode() + response
                    )
                else:
                    sock.sendall(struct.pack('!H', len(response)) + response)
        except OSError:
            pass


def _synthetic_reports(case_specs, rounds, per_transport_samples, *, outcomes_override=None,
                       sent_override=None):
    """Build valid synthetic compare reports and trace for deterministic decision tests."""
    reports = {}
    trace = []
    outcomes_override = outcomes_override or {}
    sent_override = sent_override or {}

    for round_idx in range(rounds):
        for case_idx in range(len(case_specs)):
            matches = {}
            for name in lab.COMPARISON:
                override = outcomes_override.get((name, case_idx, round_idx), 'match')
                if override == 'match':
                    sample = per_transport_samples[name][round_idx * len(case_specs) + case_idx]
                    matches[name] = sample
            trace.append((round_idx, case_idx, matches))

    for name in lab.COMPARISON:
        rows = []
        summary_outcomes = {}
        all_samples = []
        matched_total = 0
        for case_idx, (qtype, rcode, count) in enumerate(case_specs):
            row_outcomes = {}
            row_samples = []
            row_matched = 0
            observed_rcodes = {}
            for round_idx in range(rounds):
                outcome = outcomes_override.get((name, case_idx, round_idx), 'match')
                row_outcomes[outcome] = row_outcomes.get(outcome, 0) + 1
                summary_outcomes[outcome] = summary_outcomes.get(outcome, 0) + 1
                if outcome == 'match':
                    row_matched += 1
                    ms = per_transport_samples[name][round_idx * len(case_specs) + case_idx]
                    row_samples.append(ms)
                    all_samples.append(ms)
                    observed_rcodes[rcode] = observed_rcodes.get(rcode, 0) + 1
                elif outcome in ('rcode_mismatch', 'answer_mismatch', 'truncated'):
                    obs = 'SERVFAIL' if outcome == 'rcode_mismatch' else rcode
                    observed_rcodes[obs] = observed_rcodes.get(obs, 0) + 1
            matched_total += row_matched
            rows.append({
                'index': case_idx,
                'type': qtype,
                'expected_rcode': rcode,
                'expected_count': count,
                'attempts': rounds,
                'matched': row_matched,
                'outcomes': row_outcomes,
                'tcp_fallback_outcomes': {},
                'observed_rcodes': observed_rcodes,
                'latency_ms': lab._latency(row_samples),
            })
        queries = len(case_specs) * rounds
        paired = [matches[name] for _, _, matches in trace if len(matches) == len(lab.COMPARISON)]
        mismatched = sum(summary_outcomes.get(c, 0) for c in baseline_mod.MISMATCH_OUTCOMES)
        failed = queries - matched_total
        reports[name] = {
            'cases': rows,
            'summary': {
                'queries': queries,
                'sent': sent_override.get(name, queries),
                'tcp_fallbacks': 0,
                'matched': matched_total,
                'failed': failed,
                'mismatched': mismatched,
                'missing': failed - mismatched,
                'timeouts': summary_outcomes.get('timeout', 0),
                'outcomes': summary_outcomes,
                'warnings': {'recursion_available': 0, 'not_authoritative': 0},
                'latency_ms': lab._latency(all_samples),
                'paired_latency_ms': lab._latency(paired),
            },
        }
    return reports, trace


class DnsBaselineTests(unittest.TestCase):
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

    def serve(self, *, doh=False, leaf=None, zone=None, delays=None):
        leaf = leaf or self.trusted
        chain = self.directory / 'server.pem'
        key = self.directory / 'server.key'
        chain.write_bytes(pem(leaf))
        key.write_bytes(private_key(leaf))
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(chain, key)
        server = self.enterContext(_ThreadingSecureServer((lab.HOST, 0), _BaselineSecureHandler))
        server.address = f'{lab.HOST}:{server.server_address[1]}'
        server.context, server.zone, server.doh = context, zone or self.zone, doh
        server.received, server.http, server.override = [], [], None
        server.delays = list(delays or [])
        server.stall, server.release = False, threading.Event()
        thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
        thread.start()
        self.addCleanup(thread.join, 3)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.release.set)
        return server

    def assert_anonymous(self, payload, extra_markers=()):
        blob = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        for marker in (*SECRETS, b'private', b'Synthetic', b'test-only.pem',
                       str(self.directory).encode(), *extra_markers):
            self.assertNotIn(marker, blob)

    def run_cli(self, dot, doh, document, *extra, expected_status=0):
        env = dict(os.environ, HTTPS_PROXY='http://proxy.invalid:8080', NO_PROXY='')
        result = subprocess.run(
            [sys.executable, '-B', '-m', 'proxy_workbench', 'dns-lab', 'compare',
             '--server', self.plain, '--dot', dot.address, '--doh', doh.address,
             '--ca-file', str(self.ca_file), '--cases', '-', '--qps', '50', *extra],
            input=json.dumps(document).encode(), cwd=ROOT, timeout=20,
            capture_output=True, env=env,
        )
        self.assert_anonymous(result.stdout + result.stderr)
        self.assertEqual((result.returncode, result.stderr), (expected_status, b''))
        return result.stdout

    def test_opt_in_preserves_legacy_compare_output_exactly(self):
        dot, doh = self.serve(), self.serve(doh=True)
        document = cases(case(), case('v6.lab.invalid', 'AAAA', ['2001:db8::10']))
        report = lab.compare_lab(
            self.plain, document, dot=dot.address, doh=doh.address,
            ca_file=self.ca_file, qps=50,
        )
        self.assert_anonymous(report)
        self.assertEqual(set(report), {'version', 'mode', 'rounds', 'transports', 'summary', 'verdict'})
        self.assertEqual(report['summary'], dict(queries=8, sent=8, matched=8, mismatched=0, failed=0, missing=0))
        stdout = self.run_cli(dot, doh, document, expected_status=0)
        cli_report = json.loads(stdout)
        self.assertEqual(set(cli_report), {'version', 'mode', 'rounds', 'transports', 'summary', 'verdict'})

    def test_recommendation_selects_only_complete_correct_transport_and_separates_timeouts(self):
        # Case 0 passes everywhere; case 1 truncates UDP; DoT returns wrong answer; DoH drops/times out.
        changed = lab.LoopbackZone(dict(RECORDS, **{'a.lab.test': {'A': ['192.0.2.99']}}))
        silent = lab.LoopbackZone(RECORDS, faults={'a.lab.test': {'drop_tcp'}})
        dot = self.serve(zone=changed)
        doh = self.serve(doh=True, zone=silent)
        wide = case('wide.lab.test', 'AAAA', RECORDS['wide.lab.test']['AAAA'])
        document = cases(case(), wide)

        report = lab.compare_lab(
            self.plain, document, dot=dot.address, doh=doh.address,
            ca_file=self.ca_file, rounds=1, timeout=0.15, qps=50, recommend=True,
        )
        self.assert_anonymous(report)
        self.assertEqual(report['verdict'], 'fail')
        rec = report['recommendation']
        self.assertEqual(rec['status'], 'recommended')
        self.assertEqual(rec['recommended_transport'], 'tcp')
        self.assertEqual(rec['decided_by'], 'correctness')
        self.assertEqual(rec['eligible_transports'], ['tcp'])
        self.assertEqual(rec['priority_order'], ['correctness', 'unexpected_failures', 'common_latency', 'stability'])
        self.assertEqual(rec['timeouts']['total'], 1)
        self.assertEqual(rec['timeouts']['transports_affected'], ['doh'])
        self.assertEqual(rec['timeouts']['by_transport']['doh']['affected_cases'], [0])
        self.assertEqual(rec['uncomparable']['ineligible_transports'], {
            'udp': ['truncated'],
            'dot': ['answer_mismatch'],
            'doh': ['timeout'],
        })
        self.assertEqual(rec['uncomparable']['uncomparable_cases'], [0, 1])
        self.assertIn('only_eligible_transport', rec['reasons'])
        self.assertIn('single_round', rec['reasons'])
        self.assertEqual(rec['ranking'][0]['transport'], 'tcp')
        self.assertTrue(rec['ranking'][0]['eligible'])

    def test_no_eligible_transport_and_unexpected_failure_ranking_priority(self):
        # All 4 transports fail at least once: none may be recommended; ranking prioritizes correctness then unexpected_failures.
        specs = [('A', 'NOERROR', 1), ('AAAA', 'NOERROR', 40)]
        samples = {name: [5.0, 5.0] for name in lab.COMPARISON}
        outcomes = {
            ('udp', 1, 0): 'truncated',   # matched=1, unexpected=0
            ('tcp', 0, 0): 'timeout',     # matched=1, unexpected=1
            ('dot', 0, 0): 'tls_error',   # matched=1, unexpected=1
            ('doh', 0, 0): 'http_status', # matched=1, unexpected=1
            ('doh', 1, 0): 'timeout',     # matched=0, unexpected=2
        }
        reports, trace = _synthetic_reports(specs, 1, samples, outcomes_override=outcomes)
        rec = baseline_mod.recommend_transport(reports, lab.load_cases(cases(case(), case('wide.lab.test', 'AAAA', RECORDS['wide.lab.test']['AAAA']))), 1, trace=trace)
        self.assertEqual(rec['status'], 'no_eligible_transport')
        self.assertIsNone(rec['recommended_transport'])
        self.assertEqual(rec['eligible_transports'], [])
        self.assertEqual(rec['ranking'][0]['transport'], 'udp')
        self.assertEqual(rec['ranking'][0]['unexpected_failures'], 0)
        self.assertEqual(rec['ranking'][-1]['transport'], 'doh')
        self.assertEqual(rec['ranking'][-1]['unexpected_failures'], 2)

    def test_common_latency_decides_among_eligible_transports_even_when_udp_truncates(self):
        # UDP truncates wide.lab.test, while tcp, dot, doh complete all 4 queries across 2 rounds.
        # Keep the gaps wider than a scheduling slice on busy shared hosts.
        # All three ranks and the winning criterion are checked below.
        dot = self.serve(delays=[0.10] * 4)
        doh = self.serve(doh=True, delays=[0.30] * 4)
        wide = case('wide.lab.test', 'AAAA', RECORDS['wide.lab.test']['AAAA'])
        report = lab.compare_lab(
            self.plain, cases(case(), wide), dot=dot.address, doh=doh.address,
            ca_file=self.ca_file, rounds=2, timeout=1.0, qps=50, recommend=True,
        )
        self.assert_anonymous(report)
        rec = report['recommendation']
        self.assertEqual(rec['status'], 'recommended')
        self.assertEqual(rec['recommended_transport'], 'tcp')
        self.assertEqual(rec['decided_by'], 'common_latency')
        self.assertEqual(rec['eligible_transports'], ['tcp', 'dot', 'doh'])
        self.assertEqual(rec['uncomparable']['all_four_paired_samples'], 2)
        self.assertEqual(rec['uncomparable']['eligible_common_samples'], 4)
        self.assertEqual([r['transport'] for r in rec['ranking'][:3]], ['tcp', 'dot', 'doh'])

    def test_stability_tiebreaker_and_explicit_tie_when_indistinguishable(self):
        specs = [('A', 'NOERROR', 1)]
        parsed = lab.load_cases(cases(case()))
        # Median tied (~10.0 ms), but tcp has stable tail (p95=10.5) while dot has high tail spike (p95=40.0).
        samples_stab = {
            'udp': [10.0, 10.1, 10.2, 10.3, 10.4, 35.0],
            'tcp': [10.0, 10.1, 10.2, 10.3, 10.4, 10.5],
            'dot': [10.0, 10.1, 10.2, 10.3, 10.4, 40.0],
            'doh': [25.0, 25.0, 25.0, 25.0, 25.0, 25.0],
        }
        reports, trace = _synthetic_reports(specs, 6, samples_stab)
        rec = baseline_mod.recommend_transport(reports, parsed, 6, trace=trace)
        self.assertEqual(rec['status'], 'recommended')
        self.assertEqual(rec['recommended_transport'], 'tcp')
        self.assertEqual(rec['decided_by'], 'stability')
        self.assertEqual(rec['reasons'], ['latency_tied_lowest_tail_spread'])

        # All metrics within tie margins -> explicit tie.
        samples_tie = {
            'udp': [10.0, 10.2, 10.1, 10.3],
            'tcp': [10.2, 10.4, 10.3, 10.5],
            'dot': [30.0, 30.0, 30.0, 30.0],
            'doh': [35.0, 35.0, 35.0, 35.0],
        }
        reports_tie, trace_tie = _synthetic_reports(specs, 4, samples_tie)
        rec_tie = baseline_mod.recommend_transport(reports_tie, parsed, 4, trace=trace_tie)
        self.assertEqual(rec_tie['status'], 'tie')
        self.assertIsNone(rec_tie['recommended_transport'])
        self.assertEqual(rec_tie['tied_transports'], ['udp', 'tcp'])
        self.assertIsNone(rec_tie['decided_by'])

    def test_insufficient_data_on_single_sample_and_budget_exhaustion(self):
        dot, doh = self.serve(), self.serve(doh=True)
        # Single case x single round: all 4 eligible, but < MIN_COMPARISON_SAMPLES (2).
        single = lab.compare_lab(
            self.plain, cases(case()), dot=dot.address, doh=doh.address,
            ca_file=self.ca_file, rounds=1, qps=50, recommend=True,
        )
        self.assertEqual(single['recommendation']['status'], 'insufficient_data')
        self.assertIsNone(single['recommendation']['recommended_transport'])
        self.assertIn('insufficient_common_samples', single['recommendation']['reasons'])

        # Budget exhaustion via stalled DoT.
        dot.stall = True
        with patch.object(lab, 'RUN_BUDGET_S', 0.4):
            exhausted = lab.compare_lab(
                self.plain, cases(case()), dot=dot.address, doh=doh.address,
                ca_file=self.ca_file, rounds=2, timeout=3.0, qps=50, recommend=True,
            )
        rec = exhausted['recommendation']
        self.assertEqual(rec['status'], 'insufficient_data')
        self.assertIsNone(rec['recommended_transport'])
        self.assertIn('budget_exhausted', rec['reasons'])
        self.assertTrue(rec['uncomparable']['budget_exhausted_transports'])
        self.assertTrue(any(
            row['status'] == 'incomplete' and 'budget_exhausted' in row['conditions']
            for row in exhausted['case_conditions']
        ))

    def test_per_case_conditions_cover_mixed_scenarios(self):
        bad_dot = self.serve(leaf=issue('Untrusted synthetic server', is_ca=False))
        good_doh = self.serve(doh=True)
        wide = case('wide.lab.test', 'AAAA', RECORDS['wide.lab.test']['AAAA'])
        absent = case('missing.lab.test', 'A', None, 'NXDOMAIN')
        report = lab.compare_lab(
            self.plain, cases(case(), wide, absent),
            dot=bad_dot.address, doh=good_doh.address,
            ca_file=self.ca_file, rounds=1, qps=50, recommend=True,
        )
        self.assert_anonymous(report)
        rows = report['case_conditions']
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]['passing_transports'], ['udp', 'tcp', 'doh'])
        self.assertEqual(rows[0]['failing_transports'], ['dot'])
        self.assertIn('tls_failure', rows[0]['conditions'])
        self.assertIn('not_paired_comparable', rows[0]['conditions'])

        self.assertEqual(rows[1]['passing_transports'], ['tcp', 'doh'])
        self.assertIn('udp_truncated', rows[1]['conditions'])
        self.assertIn('tls_failure', rows[1]['conditions'])

    def test_cli_save_baseline_and_regression_comparison_end_to_end(self):
        dot = self.serve()
        doh = self.serve(doh=True)
        document = cases(case(), case('v6.lab.invalid', 'AAAA', ['2001:db8::10']))
        baseline_file = self.directory / 'baseline.json'

        stdout = self.run_cli(
            dot, doh, document, '--rounds', '2', '--timeout', '0.5',
            '--recommend', '--output', str(baseline_file), expected_status=0,
        )
        self.assertEqual(stdout, b'')
        self.assertTrue(baseline_file.is_file())
        if os.name == 'nt':
            from proxy_workbench.base.storage import private_windows as win
            api = win._Windows(baseline_file)
            handle = api._open(baseline_file, directory=False, private=True)
            try:
                acl = win._descriptor(api.security, api.kernel, handle)
                self.assertEqual(acl.replace('D:PAI', 'D:P'), f'O:{api.sid}D:P(A;;FA;;;{api.sid})')
            finally:
                api.kernel.CloseHandle(handle)
        else:
            self.assertEqual(stat.S_IMODE(baseline_file.stat().st_mode), 0o600)
        saved = json.loads(baseline_file.read_text(encoding='utf-8'))
        self.assert_anonymous(saved)
        self.assertEqual(saved['verdict'], 'pass')
        self.assertIn('run_conditions', saved)
        self.assertIn('recommendation', saved)

        # Refuse to overwrite existing output file before touching sockets.
        with patch.object(socket, 'socket', side_effect=AssertionError('unexpected network')):
            dup_out = self.run_cli(
                dot, doh, document, '--output', str(baseline_file), expected_status=2,
            )
        self.assertEqual(json.loads(dup_out)['reason'], 'output_exists')

        # Induce timeout on DoT and mismatch on DoH -> verify regression detection.
        silent_zone = lab.LoopbackZone(RECORDS, faults={'a.lab.test': {'drop_tcp'}})
        self.enterContext(silent_zone)
        wrong_zone = lab.LoopbackZone(dict(RECORDS, **{'v6.lab.invalid': {'AAAA': ['2001:db8::99']}}))
        self.enterContext(wrong_zone)
        degraded_dot = self.serve(zone=silent_zone)
        degraded_doh = self.serve(doh=True, zone=wrong_zone)

        next_file = self.directory / 'followup.json'
        stdout2 = self.run_cli(
            degraded_dot, degraded_doh, document, '--rounds', '2', '--timeout', '0.15',
            '--recommend', '--baseline', str(baseline_file), '--output', str(next_file),
            expected_status=1,
        )
        self.assertEqual(stdout2, b'')
        # Wait: timeout_s differed (0.5 vs 0.15), so let's verify not_comparable first!
        followup = json.loads(next_file.read_text(encoding='utf-8'))
        self.assertEqual(followup['baseline_comparison']['status'], 'not_comparable')
        self.assertEqual(followup['baseline_comparison']['reasons'], ['timeout_differs'])

        # Now run with matching timeout 0.5 and verify comparable regression detection.
        same_timeout_file = self.directory / 'comparable.json'
        stdout3 = self.run_cli(
            degraded_dot, degraded_doh, document, '--rounds', '2', '--timeout', '0.5',
            '--recommend', '--baseline', str(baseline_file), '--output', str(same_timeout_file),
            expected_status=1,
        )
        self.assertEqual(stdout3, b'')
        comp_report = json.loads(same_timeout_file.read_text(encoding='utf-8'))
        self.assert_anonymous(comp_report)
        cmp_block = comp_report['baseline_comparison']
        self.assertEqual(cmp_block['status'], 'comparable')
        self.assertTrue(cmp_block['compatible'])
        self.assertFalse(cmp_block['scope_verified'])
        self.assertTrue(cmp_block['timing_conditions_verified'])
        self.assertTrue(cmp_block['regression_detected'])
        self.assertIn('correctness_decreased', cmp_block['regression_reasons'])
        self.assertIn('availability_decreased', cmp_block['regression_reasons'])
        self.assertIn('timeouts_increased', cmp_block['regression_reasons'])
        self.assertIn('unexpected_failures_increased', cmp_block['regression_reasons'])
        self.assertEqual(cmp_block['transports']['dot']['availability']['timeouts']['delta'], 2)
        self.assertEqual(cmp_block['transports']['doh']['correctness']['mismatched']['delta'], 2)
        self.assertEqual(cmp_block['transports']['doh']['outcome_deltas'], {'answer_mismatch': 2, 'match': -2})

        # Chained baseline (a report that already contains baseline_comparison) is accepted.
        chained = lab.compare_lab(
            self.plain, document, dot=degraded_dot.address, doh=degraded_doh.address,
            ca_file=self.ca_file, rounds=2, timeout=0.5, qps=50, baseline=same_timeout_file,
        )
        self.assertEqual(chained['baseline_comparison']['status'], 'comparable')
        self.assertFalse(chained['baseline_comparison']['regression_detected'])

        # Legacy compare report without run_conditions is accepted as baseline.
        legacy = lab.compare_lab(
            self.plain, document, dot=dot.address, doh=doh.address,
            ca_file=self.ca_file, rounds=2, timeout=0.5, qps=50,
        )
        legacy_file = self.directory / 'legacy.json'
        legacy_file.write_text(json.dumps(legacy), encoding='utf-8')
        against_legacy = lab.compare_lab(
            self.plain, document, dot=dot.address, doh=doh.address,
            ca_file=self.ca_file, rounds=2, timeout=0.5, qps=50, baseline=legacy_file,
        )
        self.assertEqual(against_legacy['baseline_comparison']['status'], 'comparable')
        self.assertFalse(against_legacy['baseline_comparison']['timing_conditions_verified'])

    def test_task_compatibility_checks_reject_mismatched_rounds_cases_or_qps(self):
        dot, doh = self.serve(), self.serve(doh=True)
        base_doc = cases(case(), case('v6.lab.invalid', 'AAAA', ['2001:db8::10']))
        base = lab.compare_lab(
            self.plain, base_doc, dot=dot.address, doh=doh.address,
            ca_file=self.ca_file, rounds=2, timeout=0.5, qps=50, recommend=True,
        )
        base_file = self.directory / 'compat-base.json'
        base_file.write_text(json.dumps(base), encoding='utf-8')

        variants = (
            (base_doc, dict(rounds=1, timeout=0.5, qps=50), 'rounds_differs'),
            (cases(case()), dict(rounds=2, timeout=0.5, qps=50), 'case_count_differs'),
            (cases(case(), case('v6.lab.invalid', 'A', [])), dict(rounds=2, timeout=0.5, qps=50), 'case_profile_differs'),
            (base_doc, dict(rounds=2, timeout=0.5, qps=40), 'qps_differs'),
        )
        for doc, opts, reason in variants:
            with self.subTest(reason=reason):
                res = lab.compare_lab(
                    self.plain, doc, dot=dot.address, doh=doh.address,
                    ca_file=self.ca_file, baseline=base_file, **opts,
                )
                self.assertEqual(res['baseline_comparison']['status'], 'not_comparable')
                self.assertFalse(res['baseline_comparison']['compatible'])
                self.assertIn(reason, res['baseline_comparison']['reasons'])
                self.assertIsNone(res['baseline_comparison']['summary'])
                self.assertIsNone(res['baseline_comparison']['transports'])

    def test_baseline_and_output_trust_valves_reject_before_any_socket(self):
        dot, doh = self.serve(), self.serve(doh=True)
        valid_doc = cases(case())
        valid_report = lab.compare_lab(
            self.plain, valid_doc, dot=dot.address, doh=doh.address,
            ca_file=self.ca_file, rounds=1, qps=50, recommend=True,
        )

        # Prepare invalid baseline files.
        oversized = self.directory / 'oversized.json'
        oversized.write_bytes(b' ' * (lab.MAX_BASELINE_BYTES + 1))

        symlink_target = self.directory / 'real.json'
        symlink_target.write_text(json.dumps(valid_report), encoding='utf-8')
        symlink_path = self.directory / 'link.json'
        symlink_path.symlink_to(symlink_target)

        missing_path = self.directory / 'missing.json'
        bad_json = self.directory / 'bad.json'
        bad_json.write_text('{"version": 1, "version": 1}', encoding='utf-8')
        nan_json = self.directory / 'nan.json'
        nan_json.write_text('{"version": 1, "x": NaN}', encoding='utf-8')

        self.zone.queries = {'udp': 0, 'tcp': 0}
        with patch.object(socket, 'socket', side_effect=AssertionError('unexpected network')):
            for bad_arg, code in (
                (oversized, 'baseline_too_large'),
                (symlink_path, 'baseline_unreadable'),
                (missing_path, 'baseline_unreadable'),
                ('//server/share/base.json', 'baseline_unreadable'),
                (bad_json, 'invalid_baseline'),
                (nan_json, 'invalid_baseline'),
                (123, 'invalid_baseline'),
            ):
                with self.subTest(code=code, bad=str(bad_arg)):
                    res = lab.compare_lab(
                        self.plain, valid_doc, dot=dot.address, doh=doh.address,
                        ca_file=self.ca_file, baseline=bad_arg,
                    )
                    self.assertEqual((res['verdict'], res['reason']), ('invalid_input', code))

            # Tampered internal consistency checks.
            tampered_cases = []
            r1 = json.loads(json.dumps(valid_report))
            r1['version'] = 2
            tampered_cases.append(r1)

            r2 = json.loads(json.dumps(valid_report))
            r2['mode'] = 'self_test'
            tampered_cases.append(r2)

            r3 = json.loads(json.dumps(valid_report))
            r3['transports']['udp']['summary']['matched'] = 0
            tampered_cases.append(r3)

            r4 = json.loads(json.dumps(valid_report))
            r4['transports']['udp']['summary']['paired_latency_ms']['samples'] = 0
            tampered_cases.append(r4)

            r5 = json.loads(json.dumps(valid_report))
            r5['transports']['udp']['cases'][0]['latency_ms']['min'] = 999.0
            tampered_cases.append(r5)

            r6 = json.loads(json.dumps(valid_report))
            r6['extra_field'] = True
            tampered_cases.append(r6)

            r7 = json.loads(json.dumps(valid_report))
            r7['rounds'] = True
            tampered_cases.append(r7)

            for path, value in (
                (('transports', 'dot', 'cases', 0, 'type'), []),
                (('transports', 'doh', 'cases', 0, 'expected_rcode'), []),
                (('transports', 'udp', 'cases', 0, 'latency_ms', 'max'), 10 ** 512),
                (('run_conditions', 'case_profile', 0, 'index'), False),
                (('run_conditions', 'case_profile', 0, 'expected_count'), True),
                (('recommendation', 'status'), []),
            ):
                changed = json.loads(json.dumps(valid_report))
                target = changed
                for field in path[:-1]:
                    target = target[field]
                target[path[-1]] = value
                tampered_cases.append(changed)

            tie = json.loads(json.dumps(valid_report))
            tie['recommendation']['status'] = 'tie'
            del tie['recommendation']['recommended_transport']
            tampered_cases.append(tie)

            for idx, doc in enumerate(tampered_cases):
                with self.subTest(tampered=idx):
                    res = lab.compare_lab(
                        self.plain, valid_doc, dot=dot.address, doh=doh.address,
                        ca_file=self.ca_file, baseline=doc,
                    )
                    self.assertEqual((res['verdict'], res['reason']), ('invalid_input', 'invalid_baseline'))

            # Output collision with baseline, existing file, or UNC path rejected before any socket.
            with self.assertRaises(lab.LabInputError) as caught:
                lab.validate_output_path('//unc/share/out.json')
            self.assertEqual(caught.exception.code, 'output_unwritable')
            with self.assertRaises(lab.LabInputError) as caught:
                lab.validate_output_path(self.directory / 'new.json', disallow=(self.directory / 'new.json',))
            self.assertEqual(caught.exception.code, 'output_unwritable')
            cases_file = self.directory / 'cases.json'
            cases_file.write_text(json.dumps(valid_doc), encoding='utf-8')
            buf = io.StringIO()
            with redirect_stdout(buf):
                dup_code = lab.main([
                    'compare', '--server', self.plain, '--dot', dot.address, '--doh', doh.address,
                    '--ca-file', str(self.ca_file), '--cases', str(cases_file),
                    '--output', str(symlink_target),
                ])
            self.assertEqual(dup_code, 2)
            self.assertEqual(json.loads(buf.getvalue())['reason'], 'output_exists')

        self.assertEqual(self.zone.queries, {'udp': 0, 'tcp': 0})


if __name__ == '__main__':
    unittest.main()
