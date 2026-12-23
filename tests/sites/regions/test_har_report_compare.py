"""Saved synthetic HAR comparisons only. No live browser or remote requests."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.sites.regions import har_report_compare as compare
from tests.support.offline_guard import offline_network
from tests.sites.regions.test_redirect_report import SECRETS, SITE, entry, har


class HarReportCompareTests(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.before = self.root / 'private-before.har'
        self.after = self.root / 'private-after.har'
        self.argv = ['--domain', 'own-site.invalid', '--before', str(self.before), '--after', str(self.after)]

    def save(self, before, after):
        for path, items in ((self.before, before), (self.after, after)):
            path.write_text(json.dumps(har(*items)), encoding='utf-8')

    def check_private(self, text):
        for marker in (*SECRETS, str(self.root), 'private-', 'confidential', 'authorization'):
            self.assertNotIn(marker.lower(), text.lower())

    def cli(self, *args, expected=1):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = compare.main(self.argv + list(args))
        self.assertEqual(code, expected, err.getvalue())
        self.check_private(out.getvalue() + err.getvalue())
        if expected == 2:
            self.assertFalse(out.getvalue())
            self.assertTrue(err.getvalue().startswith('error: '))
            return
        self.assertFalse(err.getvalue())
        return json.loads(out.getvalue())

    def test_change_route_lost_and_new_steps_and_failure_recovery(self):
        a = entry(SITE + '/private-path?token=confidential', 302, location='/b')
        b = entry(SITE + '/private-path?token=confidential', 302, location='/c')
        self.save([a, entry(SITE + '/b', 200), entry(SITE + '/x', 0), entry(SITE + '/y', 204)],
                  [entry(SITE + '/y', 500), b, entry(SITE + '/c', 200), entry(SITE + '/x', 200)])
        report = self.cli()
        totals = report['totals']
        self.assertEqual((totals['changed'], totals['removed'], totals['added']), (3, 1, 1))
        self.assertEqual((totals['new_failures'], totals['recovered']), (1, 1))
        route, removed, recovered, failed, added = report['changes']
        self.assertEqual(route['fields'], ['redirect'])
        self.assertTrue(route['redirect_target_changed'])
        self.assertEqual(route['before']['chain_outcome'], 'final')
        self.assertEqual(route['after']['entry'], 2)
        self.assertIsNone(removed['after'])
        self.assertIsNone(added['before'])
        self.assertEqual(recovered['before']['failure'], 'no_response')
        self.assertEqual(failed['after']['failure'], 'http_error')

    def test_repeated_targets_and_broken_chains(self):
        first = entry(SITE + '/a', 301, location='/b')
        last = entry(SITE + '/b', 200)
        invalid = entry(SITE + '/c', 302, location='http://CONFIDENTIAL[bad')
        self.save([last, first, last, first, last, invalid], [last, first, last, first, invalid])
        report = self.cli()
        self.assertEqual(report['before']['broken_chains'], 1)
        self.assertEqual(report['after']['broken_chains'], 2)
        broken, removed = report['changes']
        self.assertEqual(broken['after']['chain_outcome'], 'target_not_observed')
        self.assertFalse(broken['redirect_target_changed'])
        self.assertEqual(broken['before']['entry'], 4)
        self.assertEqual(removed['before']['entry'], 5)

    def test_pairing_after_sort_with_original_indices_and_phase_gaps(self):
        early = entry(SITE + '/a', 200, started='2026-01-02T03:04:05Z')
        late = entry(SITE + '/a', 200, started='2026-01-02T03:04:06Z')
        early.update(time=2.125, timings={'dns': 1.5, 'ssl': -1, 'wait': 0})
        late.update(time=30)
        revised = dict(early, time=10.5, timings={'connect': 0, 'wait': 4, 'ssl': True})
        revised['request'] = dict(early['request'], url='https://SHOP.own-site.invalid:443/a#confidential')
        self.save([late, early], [revised, late])
        report = self.cli()
        [change] = report['changes']
        self.assertEqual([change['before']['entry'], change['after']['entry']], [2, 1])
        self.assertEqual(change['delta_ms'], 8.375)
        self.assertEqual(change['phase_changes_ms'], {
            'dns': {'before': 1.5, 'after': None}, 'connect': {'before': None, 'after': 0},
            'wait': {'before': 0, 'after': 4}})
        self.assertEqual(report['totals']['slower'], 1)

    def test_unavailable_time_never_treated_as_zero(self):
        e = entry(SITE, 200)
        for missing in (-1, None, False, 'CONFIDENTIAL', 10**80):
            self.save([dict(e, time=missing, timings='CONFIDENTIAL')], [dict(e, time=0)])
            report = self.cli()
            self.assertIsNone(report['changes'][0]['delta_ms'])
            self.assertEqual(report['totals']['missing_time_pairs'], 1)
            self.assertEqual(report['totals']['faster'], 0)
        del e['time']
        self.save([e], [e])
        self.assertEqual(self.cli()['before']['missing_time'], 1)

    def test_malformed_outside_and_empty_not_a_clean_comparison(self):
        self.save([{}, entry('https://badown-site.invalid', 500), entry('data:text/plain,x', 301)], [])
        report = self.cli()
        self.assertEqual(report['before']['malformed'], 1)
        self.assertEqual(report['before']['out_of_scope'], 1)
        self.assertEqual(report['before']['not_http'], 1)
        self.assertFalse(report['changes'])
        self.assertTrue(report['review_required'])

    def test_method_and_query_are_part_of_match_but_never_printed(self):
        old = entry(SITE + '/private-path?token=confidential', 200, method='CONFIDENTIAL')
        old.update(_error='CONFIDENTIAL')
        old['request']['headers'].append({'name': 'Authorization', 'value': 'CONFIDENTIAL'})
        self.save([old, entry(SITE + '/?x=1', 200)], [entry(old['request']['url'], 200), entry(SITE + '/?x=2', 200)])
        report = self.cli()
        self.assertEqual((report['totals']['added'], report['totals']['removed']), (2, 2))
        self.save([old], [old])
        self.assertFalse(self.cli(expected=0)['review_required'])

    def test_detail_limit_does_not_hide_status_behind_timing_or_reduce_counts(self):
        e = entry(SITE, 200)
        self.save([e] * 1001, [dict(e, time=0)] * 1000 + [entry(SITE, 503)])
        report = self.cli('--max-rows', '1')
        self.assertEqual(report['totals']['omitted'], 1000)
        self.assertEqual(report['totals']['faster'], 1000)
        self.assertEqual(report['changes'][0]['after']['entry'], 1001)

    def test_input_errors_do_not_echo_data_or_write_output(self):
        self.cli(expected=2)
        self.save([entry(SITE, 200)] * 2, [])
        for args in (['--max-rows', '0'], ['--max-bytes', '9'], ['--max-bytes', '999999999'],
                     ['--max-steps', '51'], ['--max-rows', 'CONFIDENTIAL'], ['--unknown', 'CONFIDENTIAL']):
            self.cli(*args, expected=2)
        with patch.object(compare.rr, 'MAX_ENTRIES', 1):
            self.cli(expected=2)
        self.save([entry(SITE, 123456789)], [])
        self.cli(expected=2)
        out = self.root / 'private-out.json'
        for data in (b'{CONFIDENTIAL', b'{"CONFIDENTIAL":NaN}', b'9' * 5000, b'\xff'):
            self.after.write_bytes(data)
            self.before.write_text(json.dumps(har()), encoding='utf-8')
            self.cli('--output', str(out), expected=2)
            self.assertFalse(out.exists())

    def test_module_writes_private_output_and_never_replaces(self):
        self.save([entry(SITE, 200)], [entry(SITE, 0)])
        out = self.root / 'private-out.json'
        proc = subprocess.run([sys.executable, '-m', 'proxy_workbench.har_report_compare',
                               *self.argv, '--output', str(out)], capture_output=True, text=True)
        self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (1, '', ''))
        text = out.read_text(encoding='utf-8')
        self.check_private(text)
        self.assertEqual(json.loads(text)['totals']['new_failures'], 1)
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o600)
        self.cli('--output', str(out), expected=2)
        self.assertEqual(out.read_text(encoding='utf-8'), text)
