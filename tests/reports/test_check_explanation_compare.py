"""Comparison of two saved checks with explain-check --compare (N38). Synthetic reports only."""
import copy
import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from proxy_workbench.reports import check_explanation as ce
from tests.support.offline_guard import offline_network
from tests.reports.test_check_explanation import SECRETS, row, sample


def plan(targets, *, ok=False, duration=1000.0, endpoint='socks5://fixture-user:fixture-pass@203.0.113.7:1080'):
    return dict(endpoint=endpoint, ok=ok, evidence='transfer_ok' if ok else 'tcp_open', mode='basic',
                duration_ms=duration, finished_at=1765800000.0,
                targets=[dict(ok=item.get('ok', False), url='https://example.test/private-path?token=fixture',
                              detail='fixture-body', **{k: v for k, v in item.items() if k != 'ok'})
                         for item in targets])


class CheckComparisonTests(unittest.TestCase):
    def setUp(self):
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])

    def both(self, before, after, **kwargs):
        """Compare in both languages, check that no private value leaks, return the English body."""
        result = {}
        for lang in ('ru', 'en'):
            body = ce.compare(copy.deepcopy(before), copy.deepcopy(after), lang=lang, **kwargs)
            text = ce.render_comparison(body, lang)
            dumped = json.dumps(body, ensure_ascii=False)
            for secret in SECRETS:
                self.assertNotIn(secret, dumped)
                self.assertNotIn(secret, text)
            self.assertIs(body['network_used'], False)
            self.assertEqual(body['schema'], ce.COMPARE_SCHEMA)
            self.assertNotIn('action', body['before'])
            for item in body['mismatches']:
                self.assertIn(item['where'], ce.MISMATCHES)
            for pair in body['pairs']:
                self.assertEqual([s['stage'] for s in pair['stages']], list(ce.STAGES))
            result[lang] = (body, text)
        self.assertNotEqual(result['ru'][1], result['en'][1])
        return result['en'][0], result['en'][1], result['ru'][1]

    def test_recovery_shows_stage_time_and_incomplete_reason_changes(self):
        before = row([sample(error='ReadTimeout', error_code='READ_TIMEOUT', ms=5000.0),
                      sample(ok=True, status=200, attempt=2, ms=300.0)])
        after = row([sample(ok=True, status=200, ms=180.0), sample(ok=True, status=200, attempt=2, ms=250.0)],
                    is_working=True)
        body, text, ru = self.both(before, after)
        self.assertTrue(body['comparable'])
        self.assertEqual(body['mismatches'], [])
        self.assertTrue(body['verdict_changed'])
        self.assertEqual((body['before']['verdict'], body['after']['verdict']), ('undetermined', 'positive'))
        self.assertTrue(body['before']['incomplete'])
        self.assertFalse(body['after']['incomplete'])
        self.assertEqual(body['first_divergence'], {'pair': 1, 'stage': 'response'})
        self.assertEqual((body['pairs_total'], body['pairs_changed']), (2, 1))
        first, second = body['pairs']
        self.assertEqual((first['result_before'], first['result_after']), ('failed', 'passed'))
        self.assertEqual(first['total_delta_ms'], -4820.0)
        self.assertFalse(second['changed'])
        self.assertEqual(second['total_delta_ms'], -50.0)
        stages = {s['stage']: s for s in first['stages']}
        self.assertEqual((stages['response']['before'], stages['response']['after']), ('failed', 'passed'))
        self.assertEqual((stages['checks']['before'], stages['checks']['after']), ('not_reached', 'passed'))
        self.assertFalse(stages['connect']['changed'])
        self.assertEqual([(r['kind'], r['before'], r['after']) for r in body['incomplete_reasons']],
                         [('timeout', 1, 0)])
        self.assertIn('Result changed: undetermined → positive', text)
        self.assertIn('First divergence: pair 1', text)
        self.assertIn('-4820 ms', text)
        self.assertIn('Comparability: full', text)
        self.assertIn('Итог изменился: не определён → положительный', ru)
        self.assertIn('Причины неполной проверки', ru)

    def test_identical_checks_have_no_divergence(self):
        report = row([sample(proxy_status=407, error='HTTP_407', ms=120.0)])
        body, text, _ = self.both(report, report)
        self.assertTrue(body['comparable'])
        self.assertFalse(body['verdict_changed'])
        self.assertIsNone(body['first_divergence'])
        self.assertEqual(body['pairs_changed'], 0)
        self.assertEqual(body['pairs'][0]['total_delta_ms'], 0.0)
        self.assertIn('Result unchanged: negative', text)

    def test_mismatches_name_where_comparison_breaks(self):
        before = row([sample(ok=True, status=200)], is_working=True,
                     urls=('https://example.test/private-path?token=fixture',))
        after = row([sample(ok=True, status=200), sample(error='ConnectError', target=1, ms=40.0)],
                    proxy='socks5://fixture-user:fixture-pass@203.0.113.7:1080', mode='services',
                    urls=('http://example.test/private-path', 'https://example.test/private-path'))
        body, text, ru = self.both(before, after)
        self.assertFalse(body['comparable'])
        where = [(m['where'], m['pair'], m['before'], m['after']) for m in body['mismatches']]
        self.assertIn(('proxy_scheme', None, 'http', 'socks5'), where)
        self.assertIn(('mode', None, 'basic', 'services'), where)
        self.assertIn(('targets', None, 1, 2), where)
        self.assertIn(('target_scheme', 1, 'https', 'http'), where)
        self.assertIn(('attempt_missing', 2, None, 2), where)
        missing = body['pairs'][1]
        self.assertFalse(missing['comparable'])
        self.assertEqual([s['before'] for s in missing['stages']], [None] * len(ce.STAGES))
        self.assertIn('Comparability broken:', text)
        self.assertIn('pair 2: the attempt exists in only one check', text)
        self.assertIn('разная схема прокси (http → socks5)', ru)

    def test_plan_outcomes_compare_durations_and_stage_times(self):
        before = plan([dict(ok=False, code='HANDSHAKE_TIMEOUT', stage='handshake', total_ms=3000.0)])
        after = plan([dict(ok=True, status=200, total_ms=900.0, connect_ms=100.0, handshake_ms=250.0,
                           ttfb_ms=600.0, transfer_ms=300.0)], ok=True, duration=950.0)
        body, text, _ = self.both(before, after)
        self.assertTrue(body['comparable'])
        self.assertEqual(body['duration_delta_ms'], -50.0)
        self.assertEqual(body['first_divergence'], {'pair': 1, 'stage': 'handshake'})
        stages = {s['stage']: s for s in body['pairs'][0]['stages']}
        self.assertEqual(stages['handshake']['elapsed_before_ms'], 3000.0)
        self.assertEqual(stages['handshake']['elapsed_after_ms'], 250.0)
        self.assertEqual(stages['handshake']['elapsed_delta_ms'], -2750.0)
        self.assertEqual(stages['handshake']['duration_after_ms'], 150.0)
        self.assertEqual(stages['transfer']['duration_after_ms'], 300.0)
        self.assertIn('Duration change: -50 ms', text)

    def test_different_formats_are_flagged(self):
        before = row([sample(ok=True, status=200)], is_working=True)
        after = plan([dict(ok=True, status=200, total_ms=100.0)], ok=True)
        body, _, _ = self.both(before, after)
        self.assertIn(('source_format', 'result_row', 'plan_outcome'),
                      [(m['where'], m['before'], m['after']) for m in body['mismatches']])

    def test_pair_selection_and_range(self):
        before = row([sample(ok=True, status=200, attempt=n) for n in (1, 2, 3)], is_working=True)
        body, _, _ = self.both(before, before, attempt=3)
        self.assertEqual([p['pair'] for p in body['pairs']], [3])
        self.assertEqual(body['pairs_total'], 3)
        with self.assertRaises(ce.ReportFormatError) as raised:
            ce.compare(before, before, attempt=4)
        self.assertEqual(raised.exception.code, 'attempt_out_of_range')
        with self.assertRaises(ce.ReportFormatError):
            ce.compare(before, ['not a report'])

    def test_cli_compare_and_compatibility_without_flag(self):
        with tempfile.TemporaryDirectory() as folder:
            first = Path(folder) / 'first.json'
            first.write_text(json.dumps(row([sample(proxy_status=407, error='HTTP_407')])), encoding='utf-8')
            second = Path(folder) / 'second.json'
            second.write_text(json.dumps(row([sample(ok=True, status=200)], is_working=True)), encoding='utf-8')
            bad = Path(folder) / 'bad.json'
            bad.write_text('{"hello": "fixture-pass"}', encoding='utf-8')

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(ce.main([str(first), '--json', '--lang', 'en']), 0)
            self.assertEqual(json.loads(out.getvalue())['schema'], ce.SCHEMA)

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(ce.main([str(first), '--compare', str(second), '--json', '--lang', 'en']), 0)
            body = json.loads(out.getvalue())
            self.assertEqual(body['schema'], ce.COMPARE_SCHEMA)
            self.assertEqual((body['before']['verdict'], body['after']['verdict']), ('negative', 'positive'))

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(ce.main([str(first), '--compare', str(second), '--lang', 'ru']), 0)
            self.assertIn('Итог изменился: отрицательный → положительный', out.getvalue())

            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(ce.main([str(first), '--compare', str(bad), '--lang', 'en']), 2)
            self.assertEqual(out.getvalue(), '')
            self.assertIn('Second report (--compare):', err.getvalue())
            self.assertNotIn('fixture-pass', err.getvalue())

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(ce.main([str(bad), '--compare', str(second), '--json', '--lang', 'en']), 2)
            body = json.loads(out.getvalue())
            self.assertEqual((body['error'], body['input']), ('unsupported_format', 'report'))

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(ce.main(['-', '--compare', '-', '--json', '--lang', 'en']), 2)
            body = json.loads(out.getvalue())
            self.assertEqual((body['error'], body['input']), ('stdin_twice', 'compare'))

            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(ce.main([str(first), '--compare', str(second), '--attempt', '5', '--json']), 2)
            body = json.loads(out.getvalue())
            self.assertEqual(body['error'], 'attempt_out_of_range')
            self.assertNotIn('input', body)

    def test_a_late_attempt_keeps_its_recorded_step_in_a_comparison(self):
        samples = [{'ok': False, 'status': None, 'ms': 10.0, 'bytes': 0, 'target': 0, 'attempt': number,
                    'error': 'ProxyError', 'error_stage': 'handshake', 'outcome': 'transport_error',
                    'wire': {'hello': [5, 1, 0], 'selection': [5, 0], 'command': [5, 1], 'reply': [5, 5]}}
                   for number in range(1, 35)]
        row = {'proxy': 'socks5://203.0.113.10:1080', 'samples': samples, 'is_working': False, 'mode': 'basic',
               'probe_targets': [{'url': 'https://example.invalid/', 'ok': False, 'attempts': 34}], 'evidence': 'none'}
        for attempt in (1, 33):
            with self.subTest(attempt=attempt):
                shown = ce.explain(row, attempt=attempt, include_evidence=True)
                compared = ce.compare(row, row, attempt=attempt, include_evidence=True)
                self.assertEqual(compared['evidence_comparison']['stage_trace']['pairs'][0]['handshake_before'],
                                 shown['evidence_report']['stage_trace']['attempts'][0]['handshake'])


if __name__ == '__main__':
    unittest.main()
