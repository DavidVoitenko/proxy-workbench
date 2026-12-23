"""Offline home-dashboard summary of the active publication, on synthetic data only."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.gateway import home_metrics as metrics
from proxy_workbench.gateway.rotation import pool_alerts as alerts
from tests.support.offline_guard import offline_network
from tests.proxies.export.test_exportsvc_publish import NOW, scope
from tests.gateway.rotation.test_pool_alerts import SECRET, rows


FORBIDDEN = (SECRET, '203.0.113.', 'DE', 'http://', 'generation', '.generation-')


class HomeMetricsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.home / 'exports'
        self.out = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'dashboard'
        self.now = NOW + 600
        self.enterContext(patch.object(metrics, 'time', SimpleNamespace(time=lambda: self.now)))

    def publish(self, *lifetimes, expires_at=None, published_at=NOW):
        run = None if expires_at is None else dict(expires_at=expires_at)
        artifact = exportsvc.write_snapshot(
            self.root, rows(*lifetimes), scope=scope(), now=published_at, run_state=run,
            options=exportsvc.ExportOptions(published_at=published_at, readonly=False, set_ttl_seconds=10**6),
            extra=dict(private=SECRET))
        exportsvc.publish(artifact, self.root, confirm=True)
        return artifact

    def cli(self, *options, status=0):
        log = io.StringIO()
        with redirect_stdout(log), redirect_stderr(log):
            actual = metrics.main(['--data', str(self.home), *options])
        raw = log.getvalue()
        self.assertEqual(actual, status, raw)
        self.assertClean(raw)
        return raw

    def assertClean(self, text):
        for marker in (*FORBIDDEN, str(self.home)):
            self.assertNotIn(marker, text)

    def written(self):
        files = {kind: (self.out / name).read_text(encoding='utf-8') for kind, name in metrics.OUTPUT_FILES.items()}
        for text in files.values():
            self.assertClean(text)
        return files

    def test_healthy_summary_has_only_counts_and_ages(self):
        self.publish(3600, 3600, 3600, None)
        data = json.loads(self.cli())
        self.assertEqual(data, dict(schema=1, state='healthy', available=3, minimum=1, published_at=int(NOW),
                                    age_seconds=600, max_age_seconds=86400, generated_at=int(NOW + 600)))

    def test_states_follow_count_age_and_publication_lifetime(self):
        self.publish(1000, 2000, 3000)
        self.assertEqual(json.loads(self.cli('--min', '3'))['state'], 'healthy')
        self.assertEqual(json.loads(self.cli('--min', '4'))['state'], 'stale')
        self.now = NOW + 1500  # one row expired on schedule
        data = json.loads(self.cli('--min', '3'))
        self.assertEqual((data['state'], data['available']), ('stale', 2))
        self.assertEqual(json.loads(self.cli('--max-age', '1499'))['state'], 'stale')
        self.assertEqual(json.loads(self.cli('--max-age', '1500'))['state'], 'healthy')
        self.publish(5000, expires_at=NOW + 100)  # the set's own lifetime has passed
        data = json.loads(self.cli())
        self.assertEqual((data['state'], data['available']), ('stale', 0))

    def test_future_publication_cannot_vouch_for_freshness(self):
        self.publish(10**5, published_at=NOW + 10_000)
        data = json.loads(self.cli())
        self.assertEqual((data['state'], data['age_seconds']), ('stale', None))
        self.assertIn('"message": "1 working \\u00b7 stale"', self.cli('--format', 'shields'))

    def test_unpublished_and_corrupt_never_report_counts(self):
        data = json.loads(self.cli())
        self.assertEqual((data['state'], data['available'], data['published_at']), ('unpublished', None, None))
        artifact = self.publish(3600)
        (artifact.directory / 'proxies.txt').chmod(stat.S_IWUSR | stat.S_IRUSR)
        with open(artifact.directory / 'proxies.txt', 'a', encoding='utf-8') as handle:
            handle.write('tampered\n')
        data = json.loads(self.cli())
        self.assertEqual((data['state'], data['available'], data['age_seconds']), ('corrupt', None, None))
        (self.root / exportsvc.POINTER_NAME).write_text('{not json', encoding='utf-8')
        self.assertEqual(json.loads(self.cli())['state'], 'corrupt')

    def test_unexpected_check_failure_fails_closed(self):
        self.publish(3600)
        with patch.object(alerts.Publication, '_deadlines', side_effect=MemoryError):
            self.assertEqual(json.loads(self.cli())['state'], 'corrupt')

    def test_prometheus_text_has_one_state_and_omits_unknown_values(self):
        self.publish(3600, 3600)
        text = self.cli('--format', 'prometheus')
        samples = dict(line.rsplit(' ', 1) for line in text.splitlines() if not line.startswith('#'))
        self.assertEqual(samples, {
            'proxy_workbench_publication_state{state="healthy"}': '1',
            'proxy_workbench_publication_state{state="stale"}': '0',
            'proxy_workbench_publication_state{state="corrupt"}': '0',
            'proxy_workbench_publication_state{state="unpublished"}': '0',
            'proxy_workbench_publication_generated_timestamp_seconds': str(int(NOW + 600)),
            'proxy_workbench_publication_available': '2',
            'proxy_workbench_publication_published_timestamp_seconds': str(int(NOW)),
            'proxy_workbench_publication_age_seconds': '600'})
        for line in text.splitlines():
            if line.startswith('#'):
                self.assertRegex(line, r'^# (HELP|TYPE) proxy_workbench_publication_[a-z_]+ ')
        self.assertNotIn('proxy_workbench_gateway_', text)
        (self.root / exportsvc.POINTER_NAME).write_text('[]', encoding='utf-8')
        text = self.cli('--format', 'prometheus')
        self.assertIn('proxy_workbench_publication_state{state="corrupt"} 1', text)
        self.assertNotRegex(text, r'_(available|age_seconds|published_timestamp_seconds) ')
        self.assertNotIn('NaN', text)

    def test_shields_endpoint_schema(self):
        cases = []
        cases.append(json.loads(self.cli('--format', 'shields')))
        self.publish(10**5, 10**5)
        cases.append(json.loads(self.cli('--format', 'shields', '--label', 'free proxies')))
        self.now = NOW + 3 * 86400
        cases.append(json.loads(self.cli('--format', 'shields')))
        (self.root / exportsvc.POINTER_NAME).write_text('{}', encoding='utf-8')
        cases.append(json.loads(self.cli('--format', 'shields')))
        self.assertEqual(cases, [
            dict(schemaVersion=1, label='proxies', message='not published', color='lightgrey',
                 cacheSeconds=300, isError=True),
            dict(schemaVersion=1, label='free proxies', message='2 working · 10 min ago', color='brightgreen',
                 cacheSeconds=300),
            dict(schemaVersion=1, label='proxies', message='0 working · 3 d ago · stale', color='orange',
                 cacheSeconds=300),
            dict(schemaVersion=1, label='proxies', message='check failed', color='red',
                 cacheSeconds=300, isError=True)])
        for case in cases:
            self.assertLessEqual(set(case), {'schemaVersion', 'label', 'message', 'color', 'cacheSeconds', 'isError'})
        for seconds, text in ((0, 'just now'), (59, 'just now'), (60, '1 min ago'), (7200, '2 h ago')):
            self.assertEqual(metrics._age(seconds), text)

    def test_write_replaces_all_files_atomically_and_reports_failure(self):
        self.publish(3600, 3600)
        self.assertEqual(json.loads(self.cli('--write', str(self.out))),
                         dict(result='written', state='healthy', available=2))
        files = self.written()
        self.assertEqual(json.loads(files['json'])['state'], 'healthy')
        self.assertIn('state="healthy"} 1', files['prometheus'])
        self.assertEqual(sorted(os.listdir(self.out)), sorted(metrics.OUTPUT_FILES.values()))
        for name in metrics.OUTPUT_FILES.values():
            self.assertEqual(stat.S_IMODE((self.out / name).stat().st_mode), 0o666 if os.name == 'nt' else 0o644)
        # The check fails afterwards: no green status may survive.
        (self.root / exportsvc.POINTER_NAME).write_text('{"kind": "published"}', encoding='utf-8')
        self.cli('--write', str(self.out))
        files = self.written()
        self.assertEqual(json.loads(files['json'])['state'], 'corrupt')
        self.assertIn('state="healthy"} 0', files['prometheus'])
        self.assertEqual(json.loads(files['shields'])['color'], 'red')
        # A failed replacement leaves no temporary files and exits 1.
        with patch.object(metrics.os, 'replace', side_effect=OSError('disk full')):
            self.assertIn('write_failed', self.cli('--write', str(self.out), status=1))
        self.assertEqual(sorted(os.listdir(self.out)), sorted(metrics.OUTPUT_FILES.values()))

    def test_missing_data_folder_overwrites_with_unpublished_and_exits_2(self):
        self.publish(3600)
        self.cli('--write', str(self.out))
        log = io.StringIO()
        missing = self.home / 'missing'
        with redirect_stdout(log), redirect_stderr(log):
            self.assertEqual(metrics.main(['--data', str(missing), '--write', str(self.out)]), 2)
        self.assertIn('local_state_error', log.getvalue())
        self.assertEqual(json.loads(self.written()['json'])['state'], 'unpublished')

    def test_output_folder_must_be_dedicated(self):
        self.publish(3600)
        for target in (self.home, self.root, self.root / 'generations', self.home.parent):
            self.assertIn('invalid_output', self.cli('--write', str(target), status=2))
        link = self.out.parent / 'link'
        link.symlink_to(self.out.parent, target_is_directory=True)
        self.assertIn('invalid_output', self.cli('--write', str(link), status=2))
        self.assertIn('invalid_output', self.cli('--write', str(self.out / 'a' / 'b'), status=2))
        self.assertFalse((self.root / metrics.OUTPUT_FILES['json']).exists())
        self.assertFalse((self.home / metrics.OUTPUT_FILES['json']).exists())

    def test_arguments_are_strict(self):
        for options in (['--min', '0'], ['--max-age', '59'], ['--label', 'x' * 40], ['--label', '<b>'],
                        ['--format', 'xml'], ['--format', 'json', '--write', str(self.out)],
                        ['--url', 'http://127.0.0.1:9/x']):
            log = io.StringIO()
            with redirect_stdout(log), redirect_stderr(log), self.assertRaises(SystemExit) as raised:
                metrics.main(['--data', str(self.home), *options])
            self.assertEqual(raised.exception.code, 2)
            self.assertNotIn('127.0.0.1', log.getvalue())
        self.assertFalse(self.out.exists())

    def test_reuses_the_verified_generation_without_rehashing(self):
        self.publish(3600)
        reader = metrics._Reader(self.root)
        with patch.object(alerts.events, '_verify_files', wraps=alerts.events._verify_files) as verify:
            for _ in range(3):
                self.assertEqual(metrics.summary(self.home, publication=reader)['state'], 'healthy')
        self.assertEqual(verify.call_count, 1)

    def test_no_listener_or_network_code(self):
        source = Path(metrics.__file__).read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'\b(socket|http\.server|urllib|HTTPConnection|_post)\b', source))


if __name__ == '__main__':
    unittest.main()
