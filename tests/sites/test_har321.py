"""Offline HAR comparison diagnostics through the regular CLI."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

from proxy_workbench import __main__
from proxy_workbench.sites import owner_fetch_har
from tests.support.offline_guard import offline_network
from tests.sites.test_owner_har_timeline import SCOPE, recording
from tests.sites.regions.test_redirect_report import SECRETS, SITE, entry, har


class HarDiagnostics(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.before = self.root / 'sensitive-before.har'
        self.after = self.root / 'sensitive-after.har'

    def save(self, before, after):
        for path, doc in ((self.before, before), (self.after, after)):
            path.write_text(json.dumps(doc), encoding='utf-8')

    def check_private(self, text):
        for marker in (*SECRETS, SCOPE, 'sensitive', str(self.root), '2026-03-04', 'owner.invalid'):
            self.assertNotIn(marker.lower(), text.lower())

    def cli(self, *args, expected=1, domain='own-site.invalid'):
        argv = ['har-compare', '--before', str(self.before), '--after', str(self.after), '--domain', domain]
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = __main__.main(argv + list(args))
        self.assertEqual(code, expected, err.getvalue())
        self.check_private(out.getvalue() + err.getvalue())
        if expected == 2:
            self.assertEqual(out.getvalue(), '')
            self.assertTrue(err.getvalue().startswith('error: '))
        else:
            self.assertEqual(err.getvalue(), '')
        return out.getvalue()

    def test_per_phase_maxima_and_worst_pair_are_independent_of_row_limit(self):
        first = entry(SITE, 200, started='2026-03-04T00:00:01Z')
        second = entry(SITE, 200, started='2026-03-04T00:00:02Z')
        third = entry(SITE, 200, started='2026-03-04T00:00:03Z')
        first.update(time=20, timings=dict(connect=12, ssl=10, wait=8, dns=0))
        second.update(time=50, timings=dict(connect=10, ssl=2, wait=40))
        self.save(har(second, first, third), har(
            dict(first, time=30.1234, timings=dict(connect=25, ssl=20, wait=5.1234, dns=-1)),
            dict(second, time=51, timings=dict(connect=1, ssl=0, wait=50)),
            dict(third, response=dict(status=503))))
        report = json.loads(self.cli('--max-rows', '1'))
        self.assertEqual(report['totals']['omitted'], 2)
        self.assertEqual(report['changes'][0]['after']['entry'], 3)
        timings = report['diagnostics']['timings']
        worst = timings['total']['largest_increase']
        self.assertEqual((worst['before_entry'], worst['after_entry'], worst['delta_ms']), (2, 1, 10.123))
        self.assertEqual(worst['phase_delta_ms'], dict(blocked=None, dns=None, connect=13, ssl=10,
                                                      connect_without_ssl=3, send=None, wait=-2.877, receive=None))
        self.assertEqual(timings['wait']['largest_increase'],
                         dict(before_entry=1, after_entry=2, before_ms=40, after_ms=50, delta_ms=10))
        self.assertEqual(timings['connect_without_ssl']['faster'], 1)
        self.assertEqual(timings['ssl']['measured'], 2)
        self.assertEqual(timings['dns']['unknown'], 3)
        text = self.cli('--format', 'text', '--max-rows', '1')
        self.assertIn('+10.123  #2 -> #1', text)
        self.assertIn('connect_without_ssl +3.000', text)
        self.assertIn('wait -2.877', text)
        self.assertIn('Changes omitted 2', text)

    def test_unknowns_do_not_mask_real_zeroes_or_create_measurements(self):
        sample = dict(entry(SITE + '/private-path?token=sensitive', 200, method='sensitive'),
                      time=0, timings=dict(connect=1, ssl=0, wait=0, dns=0), _error='sensitive')
        bad = [None, False, 'sensitive', -1, 10**80]
        updated = [dict(sample, time=v, timings=dict(connect=1, ssl=2, wait=v)) for v in bad]
        updated.extend([dict(sample, _timingsUnavailable=True), dict(sample, timings=dict(wait=0.25))])
        self.save(har(*([sample] * len(updated))), har(*updated))
        timings = json.loads(self.cli())['diagnostics']['timings']
        for field in ('total', 'wait'):
            self.assertEqual((timings[field]['measured'], timings[field]['unknown']), (1, 6))
        self.assertIsNone(timings['total']['largest_increase'])
        self.assertEqual(timings['wait']['largest_increase']['delta_ms'], 0.25)
        self.assertEqual(timings['connect_without_ssl'], dict(measured=0, unknown=7, slower=0, faster=0,
                                                              largest_increase=None))
        self.assertIn('wait 0 -> ? ms', self.cli('--format', 'text'))

    def test_persistent_new_recovered_and_unmatched_failures(self):
        ok, failed, missing = (entry(SITE, status) for status in (200, 403, 0))
        outside = entry('https://other-site.invalid', 500)
        self.save(har(failed, ok, missing, entry(SITE + '/a', 500), outside),
                  har(failed, missing, ok, entry(SITE + '/b', 502), outside))
        report = json.loads(self.cli('--max-rows', '1'))
        failures = report['diagnostics']['failures']
        self.assertEqual({name: row['count'] for name, row in failures.items()},
                         dict(new=1, recovered=1, persistent=1, added=1, removed=1))
        self.assertEqual(failures['persistent']['first']['after']['entry'], 1)
        self.assertEqual(failures['new']['first']['after']['failure'], 'no_response')
        self.assertIsNone(failures['added']['first']['before'])
        self.assertEqual(report['diagnostics']['timings']['total']['measured'], 3)
        self.assertIn('#3 no_response -> #3 200', self.cli('--format', 'text'))
        self.save(har(failed), har(failed))
        self.assertIn('#1 403 -> #1 403', self.cli('--format', 'text'))

    def test_tied_increases_keep_first_pair_and_placeholders_stay_unknown(self):
        baseline = entry(SITE, 200)
        slower = dict(baseline, time=10, timings=dict(wait=10))
        placeholder = dict(baseline, time=0, timings=dict(wait=0), _timingsUnavailable=True)
        self.save(har(baseline, baseline, placeholder), har(slower, slower, placeholder))
        timings = json.loads(self.cli())['diagnostics']['timings']
        for field in ('total', 'wait'):
            row = timings[field]
            self.assertEqual((row['measured'], row['unknown'], row['slower']), (2, 1, 2))
            self.assertEqual(row['largest_increase']['after_entry'], 1)

    def test_transfer_failure_with_status_200_and_incompatible_recordings(self):
        self.save(recording(), recording(200, 'incomplete_body', 12))
        args = ('--format', 'text')
        report = json.loads(self.cli(domain='owner.invalid'))
        delta = report['diagnostics']['failures']['new']['first']['phase_delta_ms']
        self.assertEqual(delta['wait'], 5)
        self.assertIsNone(delta['dns'])
        self.assertIn('#1 200 transfer_error incomplete_body', self.cli(*args, domain='owner.invalid'))
        self.save(recording(), recording(scope='c' * 64))
        self.cli(*args, expected=2, domain='owner.invalid')
        bad = recording()
        del bad['log'][owner_fetch_har.SCOPE_FIELD]
        self.save(recording(), bad)
        self.cli(*args, expected=2, domain='owner.invalid')

    def test_private_text_output_and_invalid_arguments(self):
        item = entry(SITE, 200)
        self.save(har(item), har(item))
        output = self.root / 'sensitive-report.txt'
        args = ('--output', str(output), '--format')
        self.cli(*args, 'sensitive', expected=2)
        self.cli(*args, 'text', '--max-rows', '0', expected=2)
        self.assertFalse(output.exists())
        self.assertFalse(self.cli(*args, 'text', expected=0))
        data = output.read_text(encoding='utf-8')
        self.assertIn('clean', data)
        self.check_private(data)
        if os.name == 'posix':
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
        self.cli(*args, 'text', expected=2)
        self.assertEqual(output.read_text(encoding='utf-8'), data)
