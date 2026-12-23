"""Offline comparison of a source assessment with an earlier saved report."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.proxies.sources import assessment
from tests.support.offline_guard import offline_network
from tests.support.workbench_support import add_candidate, store_profile, store_result


NOW = 2_000_000_000
# Generated literals pass the public-source normalizer. No traffic is allowed.
HOST = '[2001:db9:ffff:ffff::2]'
A, B, C, D = [f'http://{HOST}:{port}' for port in range(62001, 62005)]


class BaselineComparison(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'data'
        self.data.mkdir()
        self.path = self.data / db.DB_FILENAME
        self.source = self.home / 'private-list.txt'
        self.baseline = self.home / 'earlier.json'
        db.migrate(self.path, now=NOW)
        with closing(db.connect(self.path)) as conn:
            db.create_collection(conn, 'Private', collection_id='selected')
            store_profile(conn, 'fixture', dict(request_profile_digest='network', fail_fast={'min_success': .8}))
            for address in (A, B, C):
                add_candidate(conn, address, collection_id='selected')
            self.save(conn, A, 1)
            self.save(conn, B, 0)
        self.source.write_text('\n'.join((A, B, C, D)), encoding='utf-8')
        for name in ('_source_stream', 'check_proxy', 'collect', 'scan'):
            self.enterContext(patch.object(assessment.proxytool, name, side_effect=AssertionError(name)))

    @staticmethod
    def save(conn, address, score):
        store_result(conn, ('fixture', address, dict(min_target_reliability=score, error_code=None)),
                     collection_id='selected', network_id='network', checked_at=NOW - 30)

    def cli(self, *args, error=False):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), patch.object(assessment.time, 'time', return_value=NOW):
            status = assessment.main(['--data', str(self.data), '--input', str(self.source),
                                      '--profile', 'fixture', '--collection', 'selected', *args])
        self.assertEqual(status, 2 if error else 0, (out.getvalue(), err.getvalue()))
        for hidden in (HOST, '://', 'private-list', 'earlier', 'selected', 'fixture', 'secret', str(self.home)):
            self.assertNotIn(hidden, out.getvalue() + err.getvalue())
        if error:
            self.assertEqual(out.getvalue(), '')
            return json.loads(err.getvalue())['error']
        self.assertEqual(err.getvalue(), '')
        return json.loads(out.getvalue())

    def write_baseline(self, report):
        self.baseline.unlink(missing_ok=True)
        self.baseline.write_text(json.dumps(report), encoding='utf-8')

    def test_without_flag_the_report_is_unchanged(self):
        report = self.cli()
        self.assertNotIn('baseline_comparison', report)
        self.assertEqual((report['unique'], report['known'], report['passed'], report['failed']), (4, 3, 1, 1))

    def test_comparable_snapshot_reports_coverage_and_reliability_changes(self):
        self.write_baseline(self.cli())
        with closing(db.connect(self.path)) as conn:
            add_candidate(conn, D, collection_id='selected')
            self.save(conn, C, 1)
            self.save(conn, D, 1)
        report = self.cli('--baseline', str(self.baseline))
        delta = report.pop('baseline_comparison')
        self.assertEqual((report['passed'], report['failed'], report['unknown']), (3, 1, 0))
        self.assertEqual(delta, dict(
            status='comparable', reasons=[], scope_verified=False,
            count_changes=dict(unique=0, known=1, new=-1, passed=2, failed=0, expired=0,
                               inconclusive=0, no_result=-2, unknown=-2),
            coverage=dict(baseline=.5, current=1.0, change=.5),
            pass_rate=dict(baseline=.5, current=.75, change=.25)))

    def test_a_saved_comparison_can_itself_serve_as_baseline(self):
        self.write_baseline(self.cli())
        second = self.cli('--baseline', str(self.baseline))
        self.write_baseline(second)
        delta = self.cli('--baseline', str(self.baseline))['baseline_comparison']
        self.assertEqual(delta['status'], 'comparable')
        self.assertEqual(set(delta['count_changes'].values()), {0})
        self.assertEqual(delta['pass_rate']['change'], 0)

    def test_missing_measurements_leave_rate_change_unknown(self):
        earlier = self.cli()
        earlier.update(passed=0, failed=0, unknown=4, no_result=4, pass_rate=None)
        self.write_baseline(earlier)
        delta = self.cli('--baseline', str(self.baseline))['baseline_comparison']
        self.assertEqual(delta['pass_rate'], dict(baseline=None, current=.5, change=None))
        self.assertEqual(delta['coverage'], dict(baseline=0, current=.5, change=.5))

    def test_different_methodology_is_not_compared(self):
        earlier = self.cli()
        self.write_baseline(dict(earlier, source_format='fields', profile_revision=2))
        delta = self.cli('--baseline', str(self.baseline))['baseline_comparison']
        self.assertEqual(delta, dict(status='not_comparable', reasons=['source_format_differs',
                                                                       'profile_revision_differs'],
                                     scope_verified=False, count_changes=None, coverage=None, pass_rate=None))

    def test_unknown_methodology_states_a_fixed_reason_without_echo(self):
        earlier = self.cli()
        cases = ((dict(earlier, schema_version=2), 'baseline_schema_unknown'),
                 (dict(earlier, schema_version=True), 'baseline_schema_unknown'),
                 (dict(earlier, mode='secret'), 'baseline_mode_unknown'),
                 (dict(earlier, secret=A), 'baseline_fields_unrecognized'),
                 ({'schema_version': 1}, 'baseline_mode_unknown'))
        for baseline, reason in cases:
            with self.subTest(reason=reason):
                self.write_baseline(baseline)
                delta = self.cli('--baseline', str(self.baseline))['baseline_comparison']
                self.assertEqual((delta['status'], delta['reasons'], delta['coverage']), ('unknown', [reason], None))

    def test_malformed_or_inconsistent_baseline_is_refused(self):
        earlier = self.cli()
        output = self.home / 'report.json'
        for broken in (dict(earlier, known=earlier['known'] + 1), dict(earlier, passed=-1),
                       dict(earlier, pass_rate=.9), dict(earlier, pass_rate='0.5'), dict(earlier, unique=True),
                       dict(earlier, source_format=None), dict(earlier, profile_revision=0),
                       {k: v for k, v in earlier.items() if k != 'pass_rate'}, [earlier]):
            with self.subTest(broken=broken):
                self.write_baseline(broken)
                self.assertEqual(self.cli('--baseline', str(self.baseline), '--output', str(output),
                                          error=True), 'invalid_baseline')
        self.assertFalse(output.exists())
        self.baseline.write_text('{"schema_version": 1, "schema_version": 1}')
        self.assertEqual(self.cli('--baseline', str(self.baseline), error=True), 'invalid_baseline')
        self.baseline.write_text(json.dumps(earlier).replace('0.5', 'NaN'))
        self.assertEqual(self.cli('--baseline', str(self.baseline), error=True), 'invalid_baseline')
        self.baseline.write_bytes(b'\xffsecret')
        self.assertEqual(self.cli('--baseline', str(self.baseline), error=True), 'invalid_baseline')
        self.baseline.write_bytes(b' ' * (assessment.BASELINE_BYTES + 1))
        self.assertEqual(self.cli('--baseline', str(self.baseline), error=True), 'invalid_baseline')

    def test_baseline_must_be_a_local_file_outside_the_data_folder(self):
        inside = self.data / 'saved.json'
        inside.write_text(json.dumps(self.cli()))
        self.assertEqual(self.cli('--baseline', str(inside), error=True), 'baseline_inside_data')
        self.assertEqual(self.cli('--baseline', str(self.home), error=True), 'regular_file_required')
        self.assertEqual(self.cli('--baseline', str(self.home / 'missing'), error=True), 'regular_file_required')
        for path in ('https://secret.invalid/report', '//secret/share'):
            self.assertEqual(self.cli('--baseline', path, error=True), 'local_path_required')
        link = self.home / 'link.json'
        link.symlink_to(inside)
        self.assertEqual(self.cli('--baseline', str(link), error=True), 'local_path_required')


if __name__ == '__main__':
    unittest.main()
