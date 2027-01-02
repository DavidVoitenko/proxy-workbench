"""Tests for the one-command proxy checker module."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from proxy_workbench.proxies.checks import checker, engine
from proxy_workbench.proxies.checks.geography import geoip


def _fake_runner(rows_by_proxy):
    async def run(proxies, config, args, *, denylist=None):
        items = []
        for proxy in proxies:
            row = rows_by_proxy.get(proxy, {'ok': False, 'errors': ['CONNECT_FAILED'], 'latency_ms': None})
            items.append(dict(proxy=proxy, **row))
        return {'items': items}

    return run


class CheckerTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_alive_country_speed_and_forged_exclusion(self):
        geo_dir = self.home / 'geoip'
        geo_dir.mkdir()
        (geo_dir / geoip.DB_NAME).write_bytes(
            __import__('gzip').compress(b'198.51.100.1,198.51.100.255,DE\n203.0.113.1,203.0.113.255,NL\n')
        )
        rows = {
            'http://198.51.100.10:8080': {'ok': True, 'latency_ms': 120.5, 'mbps': 4.2, 'errors': []},
            'socks5://203.0.113.20:1080': {
                'ok': True, 'latency_ms': 80.0, 'mbps': 9.1, 'errors': ['TLS_CERT_FORGED'],
            },
            'http://192.0.2.30:3128': {
                'ok': True, 'latency_ms': 55.0, 'errors': [], 'reference_state': 'changed',
            },
            'http://192.0.2.40:8080': {'ok': False, 'latency_ms': None, 'errors': ['TIMEOUT']},
        }
        report = checker.check_list(
            list(rows),
            data=self.home,
            detect_protocols=False,
            allow_private_endpoints=True,
            runner=_fake_runner(rows),
        )
        self.assertEqual((report['total'], report['alive'], report['forged'], report['failed']), (4, 1, 2, 1))
        by_proxy = {item['proxy']: item for item in report['items']}
        self.assertTrue(by_proxy['http://198.51.100.10:8080']['alive'])
        self.assertEqual(by_proxy['http://198.51.100.10:8080']['country'], 'DE')
        self.assertEqual(by_proxy['http://198.51.100.10:8080']['mbps'], 4.2)
        self.assertTrue(by_proxy['socks5://203.0.113.20:1080']['forged'])
        self.assertFalse(by_proxy['socks5://203.0.113.20:1080']['alive'])
        self.assertTrue(by_proxy['http://192.0.2.30:3128']['forged'])
        self.assertFalse(by_proxy['http://192.0.2.30:3128']['alive'])

        alive_report = checker.check_list(
            list(rows), data=self.home, detect_protocols=False, allow_private_endpoints=True,
            alive_only=True, runner=_fake_runner(rows),
        )
        self.assertEqual([item['proxy'] for item in alive_report['items']], ['http://198.51.100.10:8080'])
        self.assertEqual(alive_report['forged'], 2)

    def test_stdin_file_and_formats(self):
        sample = '198.51.100.1:8080\n'
        rows = {'http://198.51.100.1:8080': {'ok': True, 'latency_ms': 42.0, 'errors': []}}
        buf = io.StringIO()
        stdin = io.TextIOWrapper(io.BytesIO(sample.encode('utf-8')))
        with (mock.patch.object(engine, '_direct_checks', side_effect=_fake_runner(rows)),
              mock.patch('sys.stdin', stdin),
              mock.patch('sys.stdout', buf)):
            code = checker.main(['--data', str(self.home), '--allow-private-endpoints', '--alive-only', '--format', 'json'])
        self.assertEqual(code, 0)
        parsed = json.loads(buf.getvalue())
        self.assertEqual(parsed['alive'], 1)
        self.assertEqual(parsed['items'][0]['proxy'], 'http://198.51.100.1:8080')

        list_file = self.home / 'list.txt'
        list_file.write_text('http://198.51.100.1:8080\n', encoding='utf-8')
        buf = io.StringIO()
        with (mock.patch.object(engine, '_direct_checks', side_effect=_fake_runner(rows)),
              mock.patch('sys.stdout', buf)):
            code = checker.main([str(list_file), '--data', str(self.home), '--allow-private-endpoints', '--format', 'table'])
        self.assertEqual(code, 0)
        self.assertIn('ALIVE', buf.getvalue())
        self.assertIn('alive=1', buf.getvalue())

        buf = io.StringIO()
        with (mock.patch.object(engine, '_direct_checks', side_effect=_fake_runner(rows)),
              mock.patch('sys.stdout', buf)):
            code = checker.main([str(list_file), '--data', str(self.home), '--allow-private-endpoints', '--format', 'txt'])
        self.assertEqual(code, 0)
        self.assertEqual(buf.getvalue(), 'http://198.51.100.1:8080\n')

    def test_csv_neutralizes_formula_injection(self):
        text = checker._format_csv([{
            'proxy': 'http://198.51.100.1:8080',
            'alive': True,
            'country': '=HYPERLINK("http://evil")',
            'latency_ms': 10,
            'mbps': None,
            'forged': False,
            'errors': ['+cmd'],
        }])
        row = next(csv.DictReader(io.StringIO(text)))
        self.assertTrue(row['country'].startswith("'="))
        self.assertTrue(row['errors'].startswith("'+"))

    def test_bounded_stdin_rejects_oversized_input(self):
        stream = io.BytesIO(b'198.51.100.1:8080\n' * 10)
        with self.assertRaises(ValueError):
            list(checker._bounded_lines(stream, max_bytes=30, max_line_bytes=64, max_candidates=100))
        stream = io.BytesIO(b'198.51.100.1:8080\n198.51.100.2:8080\n198.51.100.3:8080\n')
        with self.assertRaises(ValueError):
            list(checker._bounded_lines(stream, max_bytes=1024, max_line_bytes=64, max_candidates=2))

    def test_empty_or_invalid_input_returns_exit_2(self):
        stderr = io.StringIO()
        with mock.patch('sys.stderr', stderr):
            code = checker.main(['not-a-proxy', '--data', str(self.home)])
        self.assertEqual(code, 2)

    def test_a_wrong_file_name_is_named_instead_of_no_addresses(self):
        for name in ('my-list.txt', str(self.home / 'lists' / 'missing.csv'), 'C:\\lists\\my.txt'):
            stderr = io.StringIO()
            with self.subTest(name=name), mock.patch('sys.stderr', stderr):
                self.assertEqual(checker.main([name, '--data', str(self.home)]), 2)
                self.assertIn('No such file', stderr.getvalue())
        self.assertEqual(list(checker._read_inputs(['198.51.100.1:8080', 'socks5://proxy.example:1080'], [],
                                                   max_bytes=1024, max_line_bytes=64, max_candidates=5)),
                         ['198.51.100.1:8080', 'socks5://proxy.example:1080'])

    def test_refused_input_says_what_to_do(self):
        notepad = self.home / 'notepad.txt'
        notepad.write_text('198.51.100.1:8080\n', encoding='utf-16')
        big = self.home / 'big.txt'
        big.write_bytes(b'198.51.100.1:8080\n' * 3)
        for argument, limits, words in (
                ('http://198.51.100.1:0', {}, 'host:port'),
                (str(notepad), {}, 'not UTF-8'),
                (str(big), {'DEFAULT_SOURCE_MAX_BYTES': 20}, 'MiB'),
                (str(big), {'DEFAULT_SOURCE_MAX_CANDIDATES': 2}, 'addresses')):
            stderr = io.StringIO()
            limits = {'DEFAULT_SOURCE_MAX_BYTES': engine.DEFAULT_SOURCE_MAX_BYTES, **limits}
            with (self.subTest(words=words), mock.patch.multiple(engine, **limits),
                  mock.patch('sys.stderr', stderr)):
                self.assertEqual(checker.main([argument, '--data', str(self.home)]), 2)
                self.assertIn(words, stderr.getvalue())

    def test_certificates_that_could_not_be_compared_are_named(self):
        rows = {'socks4://198.51.100.10:1080': {'ok': True, 'latency_ms': 10.0, 'errors': [],
                                               'cert_check': 'not_compared'},
                'http://198.51.100.11:8080': {'ok': True, 'latency_ms': 10.0, 'errors': []}}
        report = checker.check_list(list(rows), data=self.home, detect_protocols=False, runner=_fake_runner(rows),
                                    allow_private_endpoints=True)
        self.assertEqual([item.get('cert_check') for item in report['items']], ['not_compared', None])
        lines = checker._format_table(report).splitlines()
        self.assertIn('certificates not compared', lines[0])
        self.assertNotIn('certificates', lines[1])

    def test_real_direct_checks_warn_only_forgery_is_marked_forged_and_excluded(self):
        async def forged_check(proxy, config, rate, own_ips=None):
            sample = {'target': 0, 'ok': True, 'status': 200, 'ms': 15.0, 'bytes': 100, 'error': None}
            row = {
                'proxy': proxy, 'reliability': 1.0, 'min_target_reliability': 1.0,
                'latency_ms': 15.0, 'jitter_ms': 0.0, 'score': 90.0,
                'successes': 1, 'requests': 1, 'checked_at': 1.0, 'samples': [sample],
                'is_working': True, 'mode': 'services', 'evidence': 'transfer_ok',
                'probe_targets': [{'ok': True, 'code': None, 'stage': None, 'status': 200,
                                   'attempts': 1, 'successes': 1, 'reliability': 1.0, 'skipped': False}],
            }
            if getattr(rate, 'cert_forgery_warn_only', False):
                row['cert_check'] = 'forged'
                row['cert_warning'] = 'TLS_CERT_FORGED'
                row['warnings'] = ['TLS_CERT_FORGED']
            else:
                row['cert_check'] = 'forged'
                row['error'] = 'TLS_CERT_FORGED'
                row['is_working'] = False
            return row

        with mock.patch.object(engine, 'check_proxy', side_effect=forged_check):
            report = checker.check_list(
                ['http://198.51.100.10:8080'], data=self.home, detect_protocols=False,
                allow_private_endpoints=True, alive_only=True,
            )
        self.assertEqual(report['alive'], 0)
        self.assertEqual(report['forged'], 1)
        self.assertEqual(report['items'], [])

    def test_speedtest_flag_configures_speedtest_in_engine_config(self):
        captured = {}

        async def runner(proxies, config, args, *, denylist=None):
            captured['config'] = config
            return {'items': [{'proxy': proxies[0], 'ok': True, 'latency_ms': 10.0, 'errors': []}]}

        checker.check_list(
            ['http://198.51.100.10:8080'], data=self.home, detect_protocols=False,
            allow_private_endpoints=True, speedtest=True, runner=runner,
        )
        self.assertIn('speedtest', captured['config'])

    def test_shared_input_limits_across_files_inline_and_expansion(self):
        first = self.home / 'a.txt'
        second = self.home / 'b.txt'
        first.write_bytes(b'198.51.100.1:8080\n')
        second.write_bytes(b'198.51.100.2:8080\n')
        with self.subTest('cross_file_bytes'), self.assertRaises(ValueError):
            list(checker._read_inputs(
                [str(first), str(second)], [], max_bytes=25, max_line_bytes=64, max_candidates=10,
            ))
        with self.subTest('cross_file_candidates'), self.assertRaises(ValueError):
            list(checker._read_inputs(
                [str(first), str(second)], [], max_bytes=1024, max_line_bytes=64, max_candidates=1,
            ))
        with self.subTest('inline_candidates'), self.assertRaises(ValueError):
            list(checker._read_inputs(
                ['198.51.100.1:8080', '198.51.100.2:8080'], [],
                max_bytes=1024, max_line_bytes=64, max_candidates=1,
            ))
        with self.subTest('expanded_schemes_limit'), self.assertRaises(ValueError):
            checker.check_list(
                ['198.51.100.1:8080', '198.51.100.2:8080'], data=self.home,
                detect_protocols=True, allow_private_endpoints=True, max_candidates=3,
                runner=_fake_runner({}),
            )

    def test_unreadable_denylist_returns_input_error_without_probing(self):
        (self.home / 'denylist.txt').write_bytes(b'\xff')
        with mock.patch('sys.stderr', io.StringIO()), mock.patch.object(engine, 'check_proxy') as check:
            code = checker.main(['http://198.51.100.1:8080', '--allow-private-endpoints',
                                 '--data', str(self.home)])
        check.assert_not_awaited()
        self.assertEqual(code, 2)

    def test_invalid_numeric_options_rejected(self):
        for kwargs in (
            {'timeout': -1}, {'timeout': float('nan')}, {'workers': 0},
            {'rate': 0}, {'max_latency': -1}, {'deadline': -1}, {'max_per_host': -1},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError) as ctx:
                checker.check_list(
                    ['http://198.51.100.10:8080'], data=self.home, detect_protocols=False,
                    allow_private_endpoints=True, runner=_fake_runner({}), **kwargs,
                )
            self.assertNotEqual(str(ctx.exception), 'NO_VALID_ADDRESSES')


if __name__ == '__main__':
    unittest.main()
