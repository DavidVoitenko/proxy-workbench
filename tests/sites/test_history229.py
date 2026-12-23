"""Offline owner-har series through the CLI, using synthetic private recordings."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.sites import owner_fetch_har as har
from tests.sites.test_owner_har_timeline import recording, SCOPE


@unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX private files')
class Series(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch('proxy_workbench.sites.owner_fetch_cli._post', side_effect=AssertionError))
        self.enterContext(patch('proxy_workbench.sites.owner_fetch_cli._header_token', side_effect=AssertionError))

    def save(self, name, doc):
        path = self.home / (name + '.har')
        path.write_text(json.dumps(doc))
        path.chmod(0o600)
        return path

    def timeline(self, name, start, *samples):
        log = samples[0]['log']
        rows = [dict(doc['log']['entries'][0], startedDateTime=f'2026-04-01T10:00:00.{i:03d}Z')
                for i, doc in enumerate(samples, start)]
        return self.save(name, dict(log=dict(log, comment=har.TIMELINE_COMMENT, entries=rows)))

    def diagnostic(self, name, stamp, status=200, *, proxy=False, scope=SCOPE):
        capture = har.Capture(scope)
        capture.diagnostics = True
        capture.proxy_refused = proxy
        capture.request_size = -1 if proxy else 800
        capture.status = status
        capture.version = 'HTTP/1.1'
        phases = dict(dns=-1, blocked=-1, connect=3, ssl=-1 if proxy else 2, send=1, wait=5, receive=0)
        doc = capture._document(har.result_for_status(status), 9, phases,
                                observed=stamp, retry_after=60 if status == 503 else None)
        return self.save(name, doc)

    def cli(self, expected, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            code = __main__.main(['owner-har', *map(str, args)])
        self.assertEqual(code, expected, err.getvalue())
        for secret in (str(self.home), SCOPE, 'secret-marker', 'owner.invalid', '2026-04-01', '176543210'):
            self.assertNotIn(secret, out.getvalue() + err.getvalue())
        if expected == 2:
            self.assertEqual(out.getvalue(), '')
            self.assertIn('error:', err.getvalue())
            return
        self.assertEqual(err.getvalue(), '')
        return json.loads(out.getvalue())

    def test_unequal_windows_success_only_times_and_failure_positions(self):
        left = self.timeline('before', 1, recording(duration=11), recording(200, 'incomplete_body'),
                             recording(duration=13), recording(duration=14))
        right = self.timeline('after', 10, recording(0, 'timeout'), recording(duration=19),
                              recording(302, 'redirect'), recording(duration=15), recording(404, 'http_error'))
        args = ['--series-before', left, '--series-after', right]
        report = self.cli(1, *args)
        self.assertEqual(report['kind'], 'owner_series_compare')
        self.assertEqual(report['mode'], 'timeline')
        self.assertEqual(report['before'], dict(samples=4, successes=3, failures=1, success_pct=75,
                                                median_ms=13, p95_ms=14))
        self.assertEqual(report['after'], dict(samples=5, successes=2, failures=3, success_pct=40,
                                               median_ms=17, p95_ms=19))
        self.assertEqual(report['success_delta_pp'], -35)
        self.assertEqual(report['median_delta_ms'], 4)
        self.assertEqual(report['review_reasons'], ['success_rate_drop', 'median_time_rise'])
        failures = {item['result']: item for item in report['failure_types']}
        self.assertEqual(failures['incomplete_body']['before_entries'], [2])
        self.assertEqual(failures['incomplete_body']['after_entries'], [])
        self.assertEqual(failures['incomplete_body']['delta_pp'], -25)
        self.assertEqual(failures['timeout']['source'], 'unknown')
        self.assertEqual(failures['redirect']['after_entries'], [3])
        self.assertEqual(failures['http_error']['diagnosis'], 'not_found')
        passed = self.cli(0, *args, '--max-success-drop-pp', 35, '--max-median-rise-ms', 4)
        self.assertFalse(passed['review_required'])
        self.assertEqual(passed['review_reasons'], [])
        failed = self.cli(1, *args, '--max-success-drop-pp', 35, '--max-median-rise-ms', 3.999)
        self.assertEqual(failed['review_reasons'], ['median_time_rise'])

    def test_do_not_compare_rounded_percentages_or_decimal_midpoints(self):
        left = self.timeline('before', 1, recording(duration=9.201), recording(duration=9.2))
        right = self.timeline('after', 5, recording(duration=9.202), recording(duration=9.201),
                              recording(503, 'http_error'))
        args = ['--series-before', left, '--series-after', right, '--max-median-rise-ms', '0.001']
        fail = self.cli(1, *args, '--max-success-drop-pp', '33.333')
        self.assertEqual(fail['review_reasons'], ['success_rate_drop'])
        self.assertEqual(fail['median_delta_ms'], 0.001)
        self.cli(0, *args, '--max-success-drop-pp', '33.334')

    def test_full_timeline_nearest_rank_and_improvement(self):
        before = self.timeline('before', 1, *(recording(duration=n) for n in range(104, 4, -1)))
        after = self.timeline('after', 101, recording(duration=5))
        report = self.cli(0, '--series-before', before, '--series-after', after)
        self.assertEqual(report['before']['samples'], 100)
        self.assertEqual(report['before']['p95_ms'], 99)
        self.assertEqual(report['median_delta_ms'], -49.5)
        self.assertEqual(report['failure_types'], [])

    def test_no_successful_transfer_is_inconclusive_even_with_relaxed_limits(self):
        left = self.timeline('before', 1, recording(200, 'fetch_failed'))
        for sample in (recording(0, 'timeout'), recording()):
            right = self.timeline('after', 2, sample)
            report = self.cli(1, '--series-before', left, '--series-after', right,
                              '--max-success-drop-pp', 100, '--max-median-rise-ms', 500)
            self.assertIsNone(report['before']['median_ms'])
            self.assertIsNone(report['before']['p95_ms'])
            self.assertIsNone(report['median_delta_ms'])
            self.assertEqual(report['review_reasons'], ['no_success_timing_pair'])

    def test_diagnostic_lists_distinguish_proxy_and_service_refusal(self):
        start = 1765432100
        a = self.diagnostic('first', start, 503, proxy=True)
        b = self.diagnostic('second', start + 1)
        c = self.diagnostic('third', start + 2, 503)
        d = self.diagnostic('last', start + 3)
        report = self.cli(0, '--series-before', a, b, '--series-after', c, d)
        self.assertEqual(report['mode'], 'diagnostics')
        self.assertEqual(report['success_delta_pp'], 0)
        self.assertEqual(report['median_delta_ms'], 0)
        proxy, site = report['failure_types']
        self.assertEqual((proxy['source'], proxy['status'], proxy['delta_pp']), ('proxy', 503, -50))
        self.assertEqual((site['source'], site['status'], site['delta_pp']), ('service', 503, 50))
        self.assertEqual((proxy['before_entries'], site['after_entries']), ([1], [1]))
        copy = self.save('copy', json.loads(a.read_text()))
        bad = self.diagnostic('other', start + 4, scope='e' * 64)
        tie = self.diagnostic('tie', start + 1, 403)
        timeline = self.timeline('timeline', 2, recording())
        for before, after in (([a, copy], [d]), ([b, a], [d]), ([a], [d, c]), ([a, b], [tie]),
                              ([a], [b, bad]), ([b], [timeline]), ([timeline, a], [d]), ([a] * 101, [d])):
            self.cli(2, '--series-before', *before, '--series-after', *after)

    def test_reject_overlap_wrong_scope_bad_layout_and_unsafe_inputs(self):
        left = self.timeline('before', 1, recording(), recording())
        for right in (left, self.timeline('overlap', 2, recording(), recording()),
                      self.timeline('wrong', 3, recording(scope='c' * 64)),
                      self.save('single', recording()), self.home / 'secret-marker'):
            self.cli(2, '--series-before', left, '--series-after', right)
        right = self.timeline('after', 4, recording(), recording())
        args = ['--series-before', left, '--series-after', right]
        self.cli(0, *args)
        raw = right.read_text()
        for mutate in (lambda row: row.update(_result='secret-marker'),
                       lambda row: row.update(time=float('nan')),
                       lambda row: row['response'].update(status=500),
                       lambda row: row['response']['content'].update(text='secret-marker')):
            doc = json.loads(raw)
            mutate(doc['log']['entries'][0])
            right.write_text(json.dumps(doc))
            self.cli(2, *args)
        right.write_text(raw.replace('"time":', '"time": 1, "time":'))
        self.cli(2, *args)
        right.write_text(raw)
        link = self.home / 'link'
        link.symlink_to(right)
        self.cli(2, '--series-before', left, '--series-after', link)
        right.chmod(0o644)
        self.cli(2, *args)

    def test_invalid_or_mixed_options_never_enter_desktop_mode(self):
        left = self.timeline('before', 1, recording())
        right = self.timeline('after', 2, recording())
        args = ['--series-before', left, '--series-after', right]
        live = ['--port', 8765, '--header-file', 'secret-marker', '--confirm-get', '--preset', 'health',
                '--output', self.home / 'out']
        for extra in (live, ['--series-before', left], ['--series-after', right], ['--review-failures', left],
                      ['--entry', 0], ['--max-success-drop-pp', '100.01'], ['--max-median-rise-ms', 'NaN'],
                      ['--max-median-rise-ms', '-1'], ['--max-success-drop-pp', 'secret-marker']):
            self.cli(2, *args, *extra)
        self.cli(2, *live, '--max-median-rise-ms', 0)
        self.cli(2, '--series-before', left)
        self.cli(2, '--series-after', right)
