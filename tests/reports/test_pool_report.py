"""Standalone HTML snapshot of the active pool, on synthetic data only."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.reports import pool_report as report
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import NOW, scope


SECRET = 'SYNTHETIC-POOL-REPORT-CANARY'
# Documentation ranges only. None of these may reach the page.
FORBIDDEN = (SECRET, '203.0.113.', '198.51.100.', '2001:db8', ':8080', ':1080', 'http://', 'socks5://',
             'user', 'pass', 'AS64500', 'Example Provider', 'generation', 'current.json', 'ranked.json')


def row(index, protocol='http', country='DE', latency=120, level='elite', life=3600, **extra):
    host = f'[2001:db8::{index + 1}]' if protocol == 'socks5' and index % 2 else f'203.0.113.{index + 7}'
    port = 1080 if protocol.startswith('socks') else 8080
    data = dict(proxy=f'{protocol}://{host}:{port}', country=country, latency_ms=latency, score=90,
                reliability=1.0, min_target_reliability=1.0, successes=3, requests=3, checked_at=NOW,
                valid_until=None if life is None else NOW + life, protocol=protocol,
                exit_ip=f'198.51.100.{index + 1}', asn='AS64500', provider='Example Provider',
                tags=[SECRET], source_keys=[SECRET], anonymity={'level': level, 'signals': [SECRET]})
    data.update(extra)
    return data


def pool():
    return [row(0, latency=50), row(1, latency=150), row(2, 'https', latency=700, level='anonymous'),
            row(3, 'socks5', 'us', latency=3000, level='transparent'), row(4, 'socks5', 'US', latency=None),
            row(5, 'socks4', 'zz9', latency=9000, level='unknown-level'),
            row(6, life=100),            # measured at NOW, expired before now
            row(7, life=None)]           # no lifetime


class PoolReportTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / 'exports'
        self.outdir = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.out = self.outdir / 'pool.html'
        self.now = NOW + 600
        self.enterContext(patch.object(report, 'time', SimpleNamespace(time=lambda: self.now)))

    def publish(self, rows, expires_at=None):
        run = None if expires_at is None else dict(expires_at=expires_at)
        artifact = exportsvc.write_snapshot(
            self.root, rows, scope=scope(), now=NOW, run_state=run,
            options=exportsvc.ExportOptions(published_at=NOW, readonly=False, set_ttl_seconds=10**6),
            extra=dict(private=SECRET))
        exportsvc.publish(artifact, self.root, confirm=True)
        return artifact

    def cli(self, *argv, status=0):
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            actual = report.main(list(argv) or ['--data', str(self.home), '--output', str(self.out)])
        text = log.getvalue()
        self.assertEqual(actual, status, text)
        self.assertNotIn(str(self.home), text)
        self.assertNotIn(SECRET, text)
        return text

    def generation(self):
        return json.loads((self.root / exportsvc.POINTER_NAME).read_text(encoding='utf-8'))['generation']

    def assertClean(self, page):
        for marker in (*FORBIDDEN, self.generation(), str(self.home), str(self.outdir)):
            self.assertNotIn(marker, page)
        # A standalone static file: no scripts, handlers, links or external resources.
        self.assertNotRegex(page, r'(?i)<script|<iframe|<object|<embed|<link|<img|<a\s|\son[a-z]+=|url\(|@import')
        self.assertNotRegex(page, r'(?i)\s(src|href|action|xlink:href)=')
        self.assertIn("default-src 'none'", page)
        # No IPv4 literal of any kind, and no host:port pair.
        self.assertIsNone(re.search(r'\b\d{1,3}(\.\d{1,3}){3}\b', page))
        self.assertIsNone(re.search(r'[0-9a-f]{1,4}(:[0-9a-f]{0,4}){2,}', page, re.I))

    def test_report_is_static_and_contains_no_addresses_or_secrets(self):
        self.publish(pool())
        # The source really carries the markers the page must not repeat.
        ranked = (self.root / 'generations' / self.generation() / 'ranked.json').read_text(encoding='utf-8')
        for marker in (SECRET, '203.0.113.', '198.51.100.', '2001:db8', 'AS64500', 'Example Provider'):
            self.assertIn(marker, ranked)
        self.assertIn('6 of 8 rows available', self.cli())
        page = self.out.read_text(encoding='utf-8')
        self.assertClean(page)
        self.assertIn('<svg role="img"', page)
        self.assertEqual(page.count('<svg'), 5)
        self.assertIn('6 of 8 published addresses are within their check lifetime.', page)
        self.assertEqual(os.stat(self.out).st_mode & 0o777, 0o666 if os.name == 'nt' else 0o600)

    def test_packaged_command_dispatches_to_the_same_reader(self):
        from proxy_workbench import __main__ as cli
        self.publish(pool())
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(['pool-report', '--data', str(self.home),
                                       '--output', str(self.out)]), 0)
        self.assertClean(self.out.read_text(encoding='utf-8'))

    def test_metrics_follow_the_publication(self):
        self.publish(pool())
        summary = report.write(str(self.home), str(self.out))
        self.assertEqual(summary['rows'], 8)
        self.assertEqual(summary['counts']['exported'], 8)
        self.assertEqual(summary['availability'], {'available': 6, 'expired': 1, 'no lifetime': 1})
        self.assertEqual(summary['protocols'], {'http': 4, 'https': 1, 'socks4': 1, 'socks5': 2})
        self.assertEqual(summary['countries'], {'DE': 5, 'US': 2, 'unknown': 1})
        self.assertEqual(summary['latency'], {'under 100 ms': 1, '100-250 ms': 3, '500-1,000 ms': 1,
                                              '2,000-5,000 ms': 1, '5,000 ms or more': 1, 'not measured': 1})
        self.assertEqual(summary['anonymity'], {'elite': 5, 'anonymous': 1, 'transparent': 1, 'unknown': 1})
        self.assertEqual((summary['published_at'], summary['generated_at']), (int(NOW), int(self.now)))
        page = self.out.read_text(encoding='utf-8')
        # Counts and shares of all published rows appear on the bars.
        for text in ('6 · 75.0%', '4 · 50.0%', '5 · 62.5%', '1 · 12.5%', 'under 100 ms', 'Availability now'):
            self.assertIn(text, page)

    def test_countries_beyond_the_largest_are_grouped(self):
        codes = [f'{a}{b}' for a in 'ABCD' for b in 'XYZW'][:report.TOP_COUNTRIES + 2]
        self.publish([row(i, country=code) for i, code in enumerate(codes)] + [row(30, country='AX')])
        summary = report.write(str(self.home), str(self.out))
        self.assertEqual(len(summary['countries']), report.TOP_COUNTRIES + 1)
        self.assertEqual(next(iter(summary['countries'])), 'AX')
        self.assertEqual(summary['countries']['other'], 2)
        self.assertEqual(sum(summary['countries'].values()), summary['rows'])

    def test_expired_publication_has_nothing_available(self):
        self.publish(pool()[:3], expires_at=NOW + 100)
        summary = report.write(str(self.home), str(self.out))
        self.assertEqual(summary['availability'], {'available': 0, 'expired': 3, 'no lifetime': 0})
        self.assertIn('0 of 3 published addresses', self.out.read_text(encoding='utf-8'))

    def test_empty_publication(self):
        self.publish([])
        self.cli()
        page = self.out.read_text(encoding='utf-8')
        self.assertIn('The active publication contains no addresses.', page)
        self.assertClean(page)

    def test_invalid_sources_fail_without_writing(self):
        missing = self.home / 'missing'
        self.assertIn('existing Workbench data directory',
                      self.cli('--data', str(missing), '--output', str(self.out), status=2))
        self.assertIn('No active publication', self.cli(status=2))
        artifact = self.publish(pool())
        ranked = self.root / 'generations' / self.generation() / 'ranked.json'
        original = ranked.read_bytes()
        ranked.write_bytes(original.replace(b'"DE"', b'"FR"', 1))  # same size, wrong checksum
        self.assertIn('failed verification', self.cli(status=2))
        ranked.write_bytes(original)
        (self.root / exportsvc.POINTER_NAME).write_text('{"kind": "published"}', encoding='utf-8')
        self.assertIn('failed verification', self.cli(status=2))
        self.assertFalse(os.path.lexists(self.out))
        self.assertTrue(artifact)

    def test_existing_or_unsafe_output_is_never_replaced(self):
        self.publish(pool())
        self.out.write_text('keep', encoding='utf-8')
        self.assertIn('new file', self.cli(status=2))
        self.assertEqual(self.out.read_text(encoding='utf-8'), 'keep')
        link = self.outdir / 'link.html'
        link.symlink_to(self.out)
        self.cli('--data', str(self.home), '--output', str(link), status=2)
        self.assertEqual(self.out.read_text(encoding='utf-8'), 'keep')
        for target in (self.home / 'pool.html', self.root / 'pool.html', self.outdir / 'pool.txt',
                       self.outdir / 'absent' / 'pool.html', 'https://example.invalid/pool.html'):
            self.cli('--data', str(self.home), '--output', str(target), status=2)
            self.assertFalse(os.path.lexists(target) if isinstance(target, Path) else False)

    def test_write_failure_removes_only_the_new_file(self):
        self.publish(pool())
        with patch.object(report.os, 'fdopen', side_effect=OSError('disk full')):
            self.assertIn('Could not', self.cli(status=2))
        self.assertFalse(os.path.lexists(self.out))
        self.assertTrue((self.root / exportsvc.POINTER_NAME).is_file())

    def test_arguments_are_strict(self):
        for argv in ([], ['--data', str(self.home)], ['--data', str(self.home), '--output', str(self.out), '--x'],
                     ['--dat', str(self.home), '--output', str(self.out)]):
            log = io.StringIO()
            with redirect_stdout(log), redirect_stderr(log), self.assertRaises(SystemExit) as raised:
                report.main(argv)
            self.assertEqual(raised.exception.code, 2)
            self.assertNotIn(str(self.home), log.getvalue())
        self.assertEqual(report._parser().prog, 'python -m proxy_workbench.pool_report')


if __name__ == '__main__':
    unittest.main()
