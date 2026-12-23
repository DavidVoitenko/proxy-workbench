"""One-off checks never persist inputs and never treat an unfinished response as a failed proxy."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.proxies.checks import engine as p
from tests.proxies.checks.test_scan_reuse_performance import PROFILE, database


A, B, C = [f'http://192.0.2.{i}:8080' for i in range(1, 4)]
MARKER = 'private-test-marker'


class DirectReportTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'must-not-be-created'
        self.calls = []
        self.enterContext(patch.object(p, 'proxy_client', self.client))
        for obj, func in ((socket.socket, 'connect'), (socket, 'getaddrinfo')):
            guard = self.enterContext(patch.object(obj, func, side_effect=AssertionError('unexpected network')))
            self.addCleanup(guard.assert_not_called)
        self.config = self.home / 'targets.json'
        targets = [{'url': f'http://service{i}.invalid/check?ref={MARKER}', 'name': MARKER,
                    'content_type': 'application/json',
                    'json_assertions': [{'path': 'ready', 'op': 'equals', 'value': True}]}
                   for i in range(2)]
        self.config.write_text(json.dumps({'targets': targets}), encoding='utf-8')

    def client(self, proxy, config):
        async def handler(request):
            self.calls.append((proxy, request.url.host))
            if proxy == B and request.url.host == 'service1.invalid':
                return httpx.Response(200, text=MARKER)
            return httpx.Response(200, json={'ready': True, 'private': MARKER})
        return httpx.AsyncClient(transport=httpx.MockTransport(handler), trust_env=False)

    def cli(self, *args, private=True):
        out, err = io.StringIO(), io.StringIO()
        command = ['test', *args, '--config', str(self.config), '--workers', '1', '--rate', '0',
                   '--data', str(self.data), '--attempts', '1']
        if private:
            command.append('--allow-private-endpoints')
        with redirect_stdout(out), redirect_stderr(err):
            code = __main__.main(command)
        self.assertNotIn(MARKER, out.getvalue() + err.getvalue())
        self.assertFalse(self.data.exists())
        return code, out.getvalue(), err.getvalue()

    def test_merge_files_and_arguments_without_repeated_calls_or_credential_echo(self):
        first = self.home / 'a.txt'
        first.write_text(f'# comment\n{B}\n192.0.2.1:8080 # repeat\nhttp://user:{MARKER}@192.0.2.5:8080\n',
                         encoding='utf-8-sig')
        second = self.home / 'b.txt'
        second.write_text(f'{B}\n{C}\n', encoding='utf-8')
        code, out, err = self.cli(A, '--input', str(first), '--input', str(second), '--format', 'json')
        self.assertEqual(code, 1)
        result = json.loads(out)
        self.assertEqual((result['unique'], result['duplicates'], result['invalid']), (3, 2, 1))
        self.assertEqual((result['checked'], result['passed'], result['failed'], result['pending']), (3, 2, 1, 0))
        self.assertEqual((result['requests'], len(self.calls)), (6, 6))
        self.assertEqual([r['proxy'] for r in result['items']], [A, B, C])
        bad = result['items'][1]
        self.assertEqual(bad['errors'], ['CONTENT_TYPE'])
        self.assertEqual([t['index'] for t in bad['targets']], [0, 1])
        self.assertEqual([t['status'] for t in bad['targets']], [200, 200])
        self.assertEqual([t['ok'] for t in bad['targets']], [True, False])
        self.assertTrue(err.strip())

    def test_file_validation_precedes_all_io_and_preserves_public_only_default(self):
        bad = self.home / 'bad.txt'
        for content, options in ((b'bad\xff', ()), (A.encode(), ('--source-max-line-bytes', '7')),
                                 (A.encode(), ('--source-max-bytes', '8')),
                                 ((A + '\n' + B).encode(), ('--source-max-candidates', '1'))):
            with self.subTest(case=options):
                bad.write_bytes(content)
                code, out, _ = self.cli(A, '--input', str(bad), '--json', *options)
                self.assertEqual((code, json.loads(out)['error']), (2, 'INVALID_INPUT'))
        code, out, _ = self.cli(A, '--json', private=False)
        self.assertEqual((code, json.loads(out)['error']), (2, 'NO_VALID_ADDRESSES'))
        self.assertEqual(self.calls, [])

    def test_passed_only_still_validates_the_last_file_before_a_one_match_search(self):
        broken = self.home / 'bad-tail.txt'
        broken.write_bytes((C + '\n').encode() * 5000 + b'\xff\n')
        code, out, _ = self.cli(A, '--want', '1', '--passed-only', '--input', str(broken), '--json')
        self.assertEqual((code, json.loads(out)['error']), (2, 'INVALID_INPUT'))
        self.assertEqual(self.calls, [])

    def test_passed_only_text_and_json_apply_the_same_latency_limit(self):
        async def slow(proxy, config, limiter):
            return dict(proxy=proxy, requests=2, successes=2, min_target_reliability=1,
                        latency_ms=51, samples=[])

        with patch.object(p, 'check_proxy', slow):
            args = [A, '--passed-only', '--max-latency', '50']
            code, out, _ = self.cli(*args)
            self.assertEqual((code, out), (1, ''))
            code, out, _ = self.cli(*args, '--json')
            report = json.loads(out)
            self.assertEqual((code, report['failed'], report['items']), (1, 1, []))

    def test_passed_only_is_rejected_outside_test_before_creating_data(self):
        err = io.StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit) as exc:
            __main__.main(['collect', '--passed-only', '--no-sources', '--data', str(self.data)])
        self.assertEqual(exc.exception.code, 2)
        self.assertIn('--passed-only', err.getvalue())
        self.assertFalse(self.data.exists())

    def test_large_json_keeps_order_across_chunks_and_reuses_all_validated_keys(self):
        class Output(io.StringIO):
            largest = 0

            def write(self, text):
                self.largest = max(self.largest, len(text))
                return super().write(text)

        addresses = [f'http://item{i}.invalid:8080' for i in range(5101)]
        path = self.home / 'addresses.txt'
        path.write_text('\r\n'.join(addresses * 2), encoding='utf-8-sig')
        out = Output()
        args = ['test', '--input', str(path), '--want', '1', '--json', '--config', str(self.config),
                '--workers', '1', '--rate', '0', '--attempts', '1', '--allow-private-endpoints',
                '--data', str(self.data)]
        with redirect_stdout(out), redirect_stderr(io.StringIO()), \
                patch.object(p, 'normalize_custom', wraps=p.normalize_custom) as parse:
            code = __main__.main(args)
        self.assertEqual((code, parse.call_count), (0, len(addresses)))
        self.assertLess(out.largest, len(out.getvalue()) // 2)
        report = json.loads(out.getvalue())
        self.assertEqual((report['duplicates'], report['pending'], report['checked']), (5101, 5100, 1))
        self.assertNotIn('passed_only', report)
        self.assertEqual([row['proxy'] for row in report['items']], addresses)
        self.assertEqual(report['items'][0]['state'], 'passed')
        self.assertTrue(all(row['state'] == 'pending' and row['errors'] == ['want_reached']
                            for row in report['items'][1:]))
        self.assertNotIn(MARKER, out.getvalue())
        self.assertFalse(self.data.exists())

    def test_want_distinguishes_two_ports_of_the_same_ip(self):
        other = A.replace(':8080', ':8181')
        code, out, _ = self.cli(A, other, C, B, '--json', '--want', '2', '--count-what', 'ip')
        result = json.loads(out)
        self.assertEqual((code, result['found'], result['goal_met']), (0, 2, True))
        self.assertEqual((result['passed'], result['pending'], result['requests']), (3, 1, 6))
        self.assertEqual(result['items'][-1]['state'], 'pending')
        self.assertIsNone(result['items'][-1]['ok'])
        code, out, _ = self.cli(A, other, '--json', '--want', '2', '--count-what', 'ip')
        result = json.loads(out)
        self.assertEqual((code, result['found'], result['stop_reason']), (1, 1, 'want_short_ip'))

    def test_local_denylist_skips_exact_proxy_and_subnet_without_spending_requests(self):
        rules = self.home / 'local-rules'
        rules.write_text(f'{A}\n192.0.2.2/32\nedge.invalid:80\n', encoding='utf-8-sig')
        other = A.replace(':8080', ':8081')
        code, out, _ = self.cli(A, B, 'edge.invalid:80', other, C, '--denylist-file', str(rules),
                                '--want', '1', '--max-requests', '2', '--json')
        report = json.loads(out)
        self.assertEqual((code, report['requests'], report['passed'], report['blocked']), (0, 2, 1, 3))
        self.assertEqual([proxy for proxy, _ in self.calls], [other, other])
        self.assertEqual([i['local_rule'] for i in report['items'][:3]], ['proxy', 'cidr', 'proxy'])
        for item in report['items'][:3]:
            self.assertEqual((item['errors'], item['requests'], item['bytes']), (['E_SCOPE_DENYLIST'], 0, 0))
        self.assertEqual(report['items'][-1]['state'], 'pending')

    def test_unreadable_enabled_rules_abort_before_network(self):
        path = self.home / 'rules'
        path.write_bytes(b'\xff')
        code, out, _ = self.cli(A, '--json', '--denylist-file', str(path))
        self.assertEqual((code, self.calls, json.loads(out)['error']), (2, [], 'DENYLIST_UNAVAILABLE'))
        code, out, _ = self.cli(A, '--json', '--denylist-file', str(path), '--no-local-denylist')
        self.assertEqual((code, json.loads(out)['passed']), (0, 1))

    def test_rules_are_prepared_once_per_target_and_never_shared_by_url_or_job(self):
        # Two definitions of the same URL require opposite answers.
        original = json.loads(self.config.read_text())
        first, second = original['targets']
        second['url'] = first['url']
        second['json_assertions'][0]['value'] = False
        self.config.write_text(json.dumps(original))
        proxies = [f'http://192.0.2.{i}:8080' for i in range(1, 13)]
        with patch.object(p, '_response_profile', wraps=p._response_profile) as prepare, \
                patch.object(p, 'probe_plan', wraps=p.probe_plan) as plan:
            code, out, _ = self.cli(*proxies, '--json', '--no-fail-fast')
        result = json.loads(out)
        self.assertEqual((code, result['requests'], result['failed']), (1, 24, 12))
        self.assertLessEqual(prepare.call_count, 4)  # load and run, independent of address count
        self.assertEqual(plan.call_count, 1)
        for item in result['items']:
            self.assertEqual([t['ok'] for t in item['targets']], [True, False])
            self.assertEqual(item['errors'], ['JSON_ASSERT'])
        second['json_assertions'][0]['value'] = True
        self.config.write_text(json.dumps(original))
        code, out, _ = self.cli(*proxies, '--json')
        self.assertEqual((code, json.loads(out)['passed']), (0, 12))

    def test_interrupted_check_is_pending_and_never_accepted_as_partial_success(self):
        for options in (('--max-requests', '1'), ('--run-max-bytes', '3')):
            with self.subTest(case=options):
                code, out, _ = self.cli(A, '--json', *options)
                result = json.loads(out)
                self.assertEqual((code, result['checked'], result['failed'], result['pending']), (1, 0, 0, 1))
                self.assertEqual(result['items'][0]['state'], 'pending')
                self.assertEqual(result['stop_reason'], 'budget_exhausted')

    def test_truncated_recheck_preserves_the_previous_result(self):
        with database(1) as (conn, proxies):
            original = conn.execute('SELECT payload FROM results').fetchone()[0]
            args = p.parser().parse_args(['scan', '--config', str(self.config), '--attempts', '1'])
            config = p.target_config(args)
            state = {}
            asyncio.run(p.scan(conn, config, workers=1, rate=0, profile_id=PROFILE, progress=False, recheck=True,
                               max_bytes=3, run_state=state))
            self.assertEqual((state['checked'], state['pending'], state['requests'], state['bytes']), (0, 1, 1, 3))
            self.assertEqual(conn.execute('SELECT payload FROM results').fetchone()[0], original)
