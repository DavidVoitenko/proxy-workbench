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
        self.assertEqual((report['total'], report['alive'], report['forged'], report['failed']), (4, 1, 2, 3))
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


if __name__ == '__main__':
    unittest.main()
