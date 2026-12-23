"""Offline service-evidence command, including engine-shaped rows and diagnostic bundles."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import diagnostics
from proxy_workbench.proxies.checks import probes, engine as proxytool
from proxy_workbench.proxies.health import summary as health
from tests.support.offline_guard import offline_network
from tests.base.test_diagnostics_bundle import row as legacy_row
from tests.proxies.health.test_target_health_regression import CONFIG, NOW, URL, control


def source():
    samples = [dict(target=i, attempt=j, status=status, ok=False, error=error, ms=10, bytes=1)
               for j in (1, 2) for i, status, error in ((0, 503, 'HTTP_503'), (1, None, 'ReadTimeout'))]
    proxy = 'http://PRIVATE-user:PRIVATE-password@192.0.2.7:8080'
    mode = probes.resolve_mode('services')
    saved = proxytool.summarize(proxy, samples, CONFIG)
    saved['mode'] = mode.name
    outcome = proxytool.plan_outcome_of(proxy, CONFIG, mode, samples)
    proxytool._stamp_evidence(saved, outcome)
    return dict(version=1, config=CONFIG, row=saved, control=control(503).to_dict(), control_at=NOW-1)


class ServiceEvidenceTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.file = self.home / 'PRIVATE-report.json'
        self.enterContext(patch.object(health.time, 'time', return_value=NOW))
        for name in ('socket.socket', 'socket.getaddrinfo', 'sqlite3.connect', 'subprocess.Popen'):
            self.enterContext(patch(name, side_effect=AssertionError(name)))
        self.enterContext(patch.object(diagnostics, 'check_control', side_effect=AssertionError('live control')))
        self.enterContext(patch.object(proxytool, 'request_once', side_effect=AssertionError('probe')))

    def cli(self, *args, error=False):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = health.main(list(map(str, args)))
        self.assertEqual(code, 2 if error else 0)
        out, err = stdout.getvalue(), stderr.getvalue()
        self.assertFalse(out if error else err)
        for marker in ('PRIVATE', str(self.home), '192.0.2.', 'http:', 'https:', '.invalid', 'ReadTimeout',
                       'HTTP_503', 'Traceback', 'example.com', '1.1.1.1', str(NOW)):
            self.assertNotIn(marker, out + err)
        return json.loads(err if error else out)

    def review(self, document, error=False):
        payload = json.dumps(document).encode()
        self.file.write_bytes(payload)
        result = self.cli('--file', self.file, error=error)
        self.assertEqual(self.file.read_bytes(), payload)
        return result

    def test_engine_row_and_optional_control_use_the_public_series_contract(self):
        doc = source()
        result = self.review(doc)
        self.assertEqual(result['sampled'], 1)
        self.assertEqual(result['total'], 1)
        first, second = result['measurements'][0]
        self.assertEqual(first, health.assess_series(doc['row'], CONFIG, 0, now=NOW,
                                                      control=doc['control'], control_at=doc['control_at']))
        self.assertEqual((first['finding'], first['attribution']), ('http_503', 'target'))
        self.assertEqual((second['finding'], second['attribution']), ('connection', 'connection'))
        for changed in (dict(doc, control_at=NOW-61), dict(doc, control_at=NOW+1),
                        dict(doc, control=control(503, url=URL+'/other').to_dict()),
                        dict(doc, control=control(200).to_dict()),
                        dict(version=1, row=doc['row'], config=CONFIG)):
            self.assertEqual(self.review(changed)['measurements'][0][0]['attribution'], 'unknown')

    def test_real_diagnostic_bundle_counts_observations_without_inventing_a_plan_or_time(self):
        bundle = diagnostics.build_bundle(environment={}, rows=[source()['row'], legacy_row()],
                                          row_total=50, control=control(503), now=NOW)
        bundle.save(self.file)
        result = self.cli('--file', self.file)
        self.assertEqual((result['total'], result['sampled']), (50, 2))
        detailed, legacy = result['measurements']
        self.assertEqual([item['counts'] for item in detailed], [{'http_503': 2}, {'timeout': 2}])
        self.assertEqual(legacy[0]['counts'], {'passed': 1})
        for item in detailed + legacy:
            self.assertEqual((item['planned'], item['complete'], item['attribution']), (None, False, 'unknown'))

    def test_rejects_mismatched_target_order_and_malformed_evidence(self):
        doc = source()
        for changed in (dict(doc, now=NOW), dict(doc, version=True), dict(doc, control_at=True),
                        dict(doc, config=dict(CONFIG, attempts=True)), dict(doc, config=dict(CONFIG, mode='tcp')),
                        dict(doc, config=dict(CONFIG, targets=CONFIG['targets'][::-1])),
                        dict(doc, control=dict(doc['control'], checked=4)), dict(doc, row=dict(doc['row'], samples={})),
                        dict(doc, config=dict(CONFIG, targets=[{'url':'file:///PRIVATE'}]))):
            self.assertEqual(self.review(changed, error=True), {'error': 'invalid_evidence'})
        for key, value in (('attempt', True), ('ok', 1), ('target', 2), ('status', '503'), ('error', [])):
            doc = source()
            doc['row']['samples'][0][key] = value
            self.assertEqual(self.review(doc, error=True), {'error': 'invalid_evidence'})

    def test_rejects_bad_bundle_counts_and_control_injection(self):
        original = diagnostics.build_bundle(environment={}, rows=[source()['row']], now=NOW).payload
        for changes in (dict(rows=dict(original['rows'], sampled=2)), dict(rows=dict(original['rows'], total=True)),
                        dict(schema_version=True), dict(control_at=NOW), dict(control={'state': 'target_outage'})):
            self.assertEqual(self.review(dict(original, **changes), error=True), {'error': 'invalid_evidence'})
        doc = source()
        doc['row']['probe_targets'][0]['attempts'] = 1
        self.assertEqual(self.review(doc, error=True), {'error': 'invalid_evidence'})

    def test_symlink_cannot_substitute_an_evidence_file(self):
        self.file.write_text(json.dumps(source()), encoding='utf-8')
        link = self.home / 'PRIVATE-link'
        try:
            link.symlink_to(self.file)
        except (OSError, NotImplementedError):
            self.skipTest('symbolic links unavailable')
        self.assertEqual(self.cli('--file', link, error=True), {'error': 'file_error'})

    def test_duplicate_keys_bad_numbers_files_and_arguments_do_not_echo_input(self):
        payload = json.dumps(source())
        for raw in (payload.replace('"version": 1', '"version":1,"version":1'),
                    payload.replace('"attempts": 2', '"attempts": NaN'),
                    payload.replace('"ms": 10', '"ms": 1e500'), '[PRIVATE', '['*2000+']'*2000):
            self.file.write_text(raw, encoding='utf-8')
            self.assertEqual(self.cli('--file', self.file, error=True), {'error': 'invalid_evidence'})
        self.file.write_bytes(b' ' * (2 * 1024**2 + 1))
        for path in (self.file, self.home, self.home / 'PRIVATE-missing', 'https://PRIVATE.invalid/',
                     '//PRIVATE-host/share', r'\\PRIVATE-host\share'):
            self.assertEqual(self.cli('--file', path, error=True), {'error': 'file_error'})
        for args in ([], ['--fi', self.file], ['--file', self.file, '--file', self.file],
                     ['--file', self.file, '--url', URL]):
            self.assertEqual(self.cli(*args, error=True), {'error': 'invalid_arguments'})
