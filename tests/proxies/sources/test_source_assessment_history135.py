"""Aggregate source histories from the real offline CLI and synthetic closed databases."""
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import time
import unittest

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.sources import assessment
from tests.proxies.sources import test_source_assessment_compare as fixture


class SourceHistory(unittest.TestCase):
    setUp = fixture.SourceAssessmentCompareTest.setUp
    cli = fixture.SourceAssessmentCompareTest.cli
    snapshot = fixture.SourceAssessmentCompareTest.snapshot
    save = staticmethod(fixture.SourceAssessmentCompareTest.save)

    def store(self, name, report):
        path = self.home / name
        path.write_text(json.dumps(report), encoding='utf-8')
        return str(path)

    def test_latest_interval_by_source_and_union_excludes_expired_or_future_causes(self):
        self.list1.write_text('\n'.join([fixture.A1, fixture.A2, fixture.A3, fixture.A4]))
        self.list2.write_text('\n'.join([fixture.A1, fixture.A5, fixture.A6]))
        inputs = ('--compare-input', str(self.list2), '--diagnostics')
        first = self.store('a.json', self.cli(*inputs))
        with closing(db.connect(self.path)) as conn:
            for address in (fixture.A3, fixture.A4, fixture.A5, fixture.A6):
                self.save(conn, address, 1)
        second = self.store('b.json', self.cli(*inputs, '--history', first))
        with closing(db.connect(self.path)) as conn:
            self.save(conn, fixture.A1, 0, error_code='TARGET_UNAVAILABLE')
            self.save(conn, fixture.A2, 0, error_code='DEVICE_DNS_FAILURE')
            self.save(conn, fixture.A3, 0, error_code='TARGET_UNAVAILABLE', valid_until=fixture.NOW)
            self.save(conn, fixture.A4, 0, error_code='DEVICE_NETWORK_DOWN', checked_at=fixture.NOW + 1)
        self.list2.write_text('\n'.join([fixture.A1, fixture.A5, fixture.A13]))
        frozen = self.snapshot()
        current = self.cli(*inputs, '--history', first, '--history', second)
        self.assertEqual(self.snapshot(), frozen)
        self.assertEqual(current['union']['inconclusive_reasons'],
                         dict(service_unavailable=1, local_network=1, other=1))
        history = current['history_comparison']
        self.assertEqual((history['status'], history['snapshot_count'], history['scope_verified']),
                         ('comparable', 3, False))
        left, right = history['inputs']
        self.assertEqual(left['passed'], [2, 4, 0])
        self.assertEqual(right['passed'], [1, 3, 1])
        self.assertEqual(history['union']['passed'], [2, 6, 1])
        self.assertEqual([x['count_changes']['passed'] for x in left['changes']], [2, -4])
        self.assertIn('more_expired', left['signals'])
        self.assertIn('more_local_network', left['signals'])
        self.assertIn('more_service_unavailable', left['signals'])
        self.assertIn('insufficient_measurements', left['signals'])
        self.assertIn('lower_known_share', right['signals'])
        self.assertIn('more_unmeasured', right['signals'])
        self.assertIsNone(left['changes'][-1]['pass_rate_change'])
        self.assertEqual(history['union']['latest_passed_change'], -5)
        self.assertEqual(history['union']['changes'][-1]['inconclusive_changes']['service_unavailable'], 1)
        self.assertEqual(len(history['union']['changes']), 2)

    def test_legacy_reasons_are_unknown_and_history_is_reusable(self):
        self.list1.write_text('\n'.join([fixture.A1, fixture.A2]))
        path = self.store('a.json', self.cli())
        with closing(db.connect(self.path)) as conn:
            self.save(conn, fixture.A1, 0, error_code='TARGET_UNAVAILABLE')
        result = self.cli('--history', path)
        series, = result['history_comparison']['inputs']
        self.assertIn('inconclusive_without_breakdown', series['signals'])
        self.assertNotIn('more_service_unavailable', series['signals'])
        self.assertIsNone(series['changes'][0]['inconclusive_changes'])
        last = self.store('b.json', result)
        self.list1.write_text(fixture.A1)
        shrink, = self.cli('--history', last)['history_comparison']['inputs']
        self.assertIn('smaller_list', shrink['signals'])
        self.assertIn('insufficient_measurements', shrink['signals'])
        self.assertNotIn('inconclusive_reasons', self.cli())

    def test_incompatible_invalid_or_private_input_cannot_substantiate_a_trend(self):
        self.list1.write_text(fixture.A1)
        original = self.cli('--diagnostics')
        mismatch = self.store('different.json', dict(original, profile_revision=2))
        block = self.cli('--history', mismatch)['history_comparison']
        self.assertEqual((block['status'], block['inputs']), ('not_comparable', []))
        invalid = self.store('broken.json', dict(original, inconclusive_reasons={'private-field': 7}))
        self.assertEqual(self.cli('--history', invalid, error=True), 'invalid_baseline')
        self.assertEqual(self.cli('--history', 'https://secret.invalid', error=True), 'local_path_required')
        self.assertEqual(self.cli('--history', mismatch, '--baseline', mismatch, error=True), 'baseline_incompatible')
        self.assertEqual(self.cli(*(['--history', mismatch] * (assessment.MAX_HISTORY + 1)), error=True),
                         'too_many_snapshots')
        self.list2.write_text(fixture.A2)
        both = self.cli('--compare-input', str(self.list2), '--diagnostics')
        both['inputs'][0]['input'] = 2
        self.assertEqual(self.cli('--history', self.store('bad.json', both), error=True), 'invalid_baseline')

    def test_module_cli_oldest_first_fresh_error_and_no_identifiers(self):
        self.list1.write_text(fixture.A1)
        now = time.time()
        def run(*extra):
            process = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench', 'source-assessment',
                                      '--input', str(self.list1), '--data', str(self.data),
                                      '--profile', 'fixture', '--collection', 'selected', *extra],
                                     cwd=Path(__file__).resolve().parents[3], text=True,
                                     capture_output=True, timeout=30)
            self.assertEqual(process.returncode, 0, process.stderr)
            for hidden in (fixture.HOST, 'secret-alpha', str(self.home), 'fixture', 'selected', '://'):
                self.assertNotIn(hidden, process.stdout + process.stderr)
            return json.loads(process.stdout)
        with closing(db.connect(self.path)) as conn:
            self.save(conn, fixture.A1, 1, checked_at=now - 10)
        before = self.store('first.json', run('--diagnostics'))
        with closing(db.connect(self.path)) as conn:
            self.save(conn, fixture.A1, 0, checked_at=now - 5, error_code='LOCAL_NETWORK_UNAVAILABLE')
        report = run('--history', before)
        series, = report['history_comparison']['inputs']
        self.assertEqual(series['passed'], [1, 0])
        self.assertIn('more_local_network', series['signals'])
