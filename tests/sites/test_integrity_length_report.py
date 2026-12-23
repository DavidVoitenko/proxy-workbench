"""Offline report of the checker's confirmed length evidence. No network, proxy or real service."""
import asyncio
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.base import i18n
from proxy_workbench.sites import integrity
from proxy_workbench.proxies.checks import engine as proxytool
from tests.support.offline_guard import offline_network


BODY = b'private-length-marker first line\nsecond line\n'
APPENDED = BODY + b'injected line\n'
SHORTER = BODY[:-7]
URL = 'https://fixture.invalid/integrity.txt'
ADDRESSES = [f'http://192.0.2.{i}:8080' for i in range(1, 5)]
PRIVATE = ('private-length-marker', 'injected', '192.0.2.', 'fixture.invalid')


class LengthReportTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(proxytool, 'proxy_client', self.client))
        self.enterContext(patch.object(i18n, 'LANG', 'en'))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.reference = self.home / 'PRIVATE-reference.txt'
        self.reference.write_bytes(BODY)
        self.config = self.home / 'rule.json'
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(integrity.main(['rule', '--reference', str(self.reference), '--url', URL]), 0)
        self.config.write_text(out.getvalue())
        self.replies = iter(())

    def client(self, proxy, config):
        return httpx.AsyncClient(transport=httpx.MockTransport(lambda request: next(self.replies)), trust_env=False)

    def file(self, name, data):
        path = self.home / name
        path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
        return path

    def saved_test_output(self, *bodies):
        """The ordinary ``test --format json`` command on synthetic replies, one address per body."""
        self.replies = iter(httpx.Response(200, content=body) for body in bodies)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            __main__.main(['test', *ADDRESSES[:len(bodies)], '--config', str(self.config), '--workers', '1',
                           '--rate', '0', '--attempts', '1', '--allow-private-endpoints',
                           '--data', str(self.home / 'unused'), '--format', 'json'])
        return self.file(f'saved-{len(bodies)}-{id(bodies)}.json', out.getvalue().encode())

    def report(self, *args, status, as_json=True):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = integrity.main(['report', '--reference', str(self.reference), *map(str, args),
                                   *(['--json'] if as_json else [])])
        text = out.getvalue() + err.getvalue()
        self.assertEqual(code, status, text)
        self.assertFalse(err.getvalue())
        for marker in (*PRIVATE, 'PRIVATE', str(self.home), 'Traceback'):
            self.assertNotIn(marker, text)
        return json.loads(out.getvalue()) if as_json else out.getvalue()

    @staticmethod
    def finding(report, code):
        return next(f for f in report['findings'] if f['code'] == code)

    @staticmethod
    def codes(report):
        return [f['code'] for f in report['findings']]

    # ------------------------------------------------------------------ saved test output

    def test_saved_test_output_explains_longer_and_shorter_without_double_counting(self):
        saved = self.saved_test_output(BODY, APPENDED, SHORTER)
        for extra in ((), ('--target-index', 0)):
            with self.subTest(extra=extra):
                report = self.report('--results', saved, *extra, status=integrity.EXIT_DIFFERENCE)
                results = report['results']
                # Length evidence stays inside "unverified"; it never becomes a digest mismatch.
                self.assertEqual(results['reference_checks'], dict(matched=1, mismatch=0, unverified=2))
                self.assertEqual(results['reference_length_checks'], dict(longer=1, shorter=1))
                self.assertEqual(results['rows_by_length'], dict(longer_only=1, shorter_only=1, both=0))
                self.assertEqual((results['unverified_without_length'], results['length_inconsistent_rows']), (0, 0))
                self.assertEqual(report['status'], 'difference')
                found = self.finding(report, 'results_length_differs')
                self.assertEqual((found['severity'], found['longer'], found['shorter'], found['rows']),
                                 ('difference', 1, 1, 2))
                self.assertIn('not proven truncation', found['message'])
                self.assertIn('no evidence of proxy tampering', found['message'])
                self.assertIn('recheck these addresses', found['message'])
                self.assertEqual(self.finding(report, 'results_unverified')['unproven'], 0)
                # A false "no mismatches" must not appear next to confirmed length differences.
                self.assertNotIn('results_matched', self.codes(report))
                self.assertNotIn('results_mismatch_everywhere', self.codes(report))

    def test_single_longer_response_is_a_difference_but_not_a_tampering_verdict(self):
        saved = self.saved_test_output(APPENDED)
        report = self.report('--results', saved, '--target-index', 0, status=integrity.EXIT_DIFFERENCE)
        self.assertNotIn('results_unverified_only', self.codes(report))
        found = self.finding(report, 'results_length_differs')
        self.assertEqual((found['longer'], found['shorter'], found['rows']), (1, 0, 1))
        self.assertIn('One address cannot tell', found['message'])
        self.assertNotIn('Shorter', found['message'])
        text = self.report('--results', saved, status=integrity.EXIT_DIFFERENCE, as_json=False)
        self.assertIn('! Confirmed length difference from the reference: longer 1, shorter 0', text)
        self.assertTrue(text.rstrip().endswith('Status: difference found'))

    def test_independent_addresses_and_a_changed_sample_point_to_the_service(self):
        saved = self.saved_test_output(SHORTER, SHORTER)
        report = self.report('--results', saved, status=integrity.EXIT_DIFFERENCE)
        self.assertIn('Independent addresses agree', self.finding(report, 'results_length_differs')['message'])
        report = self.report('--results', saved, '--sample', self.file('PRIVATE-sample', SHORTER),
                             status=integrity.EXIT_DIFFERENCE)
        self.assertEqual(report['sample']['kind'], 'truncated')
        self.assertIn('service likely changed', self.finding(report, 'results_length_differs')['message'])

    def test_russian_text_and_stable_json_codes(self):
        saved = self.saved_test_output(BODY, SHORTER)
        with patch.object(i18n, 'LANG', 'ru'):
            report = self.report('--results', saved, status=integrity.EXIT_DIFFERENCE)
            text = self.report('--results', saved, status=integrity.EXIT_DIFFERENCE, as_json=False)
        message = self.finding(report, 'results_length_differs')['message']
        for phrase in ('Проверенное несовпадение длины с эталоном: длиннее — 0, короче — 1',
                       'а не доказанная обрезка', 'не доказывает вмешательства прокси',
                       'эти адреса стоит перепроверить'):
            self.assertIn(phrase, message)
        self.assertIn('Из них с проверенной длиной', self.finding(report, 'results_unverified')['message'])
        self.assertIn('Итог: есть расхождение', text)

    # ------------------------------------------------------------------ raw rows

    def test_raw_rows_use_one_source_and_separate_unproven_attempts(self):
        """Row counters, per-target counters and per-attempt facts describe the same attempts once."""
        self.replies = iter([httpx.Response(200, content=APPENDED), httpx.Response(502)])
        targets = json.loads(self.config.read_text())['targets']
        cfg = proxytool.validate_targets(targets, SimpleNamespace(attempts=2, timeout=1, max_bytes=1048576))
        row = asyncio.run(proxytool.check_proxy(ADDRESSES[0], cfg, proxytool.Rate(0)))
        self.assertEqual(row['reference_length_checks'], dict(longer=1))
        jsonl = self.file('raw.jsonl', (json.dumps(row) + '\n').encode())
        for extra in ((), ('--target-index', 0)):
            with self.subTest(extra=extra):
                report = self.report('--results', jsonl, *extra, status=integrity.EXIT_DIFFERENCE)
                self.assertEqual(report['results']['reference_checks'], dict(matched=0, mismatch=0, unverified=2))
                self.assertEqual(report['results']['reference_length_checks'], dict(longer=1, shorter=0))
                self.assertEqual(report['results']['unverified_without_length'], 1)
                unverified = self.finding(report, 'results_unverified')
                self.assertEqual((unverified['length_changed'], unverified['unproven']), (1, 1))
                self.assertIn('no proof of truncation', unverified['message'])
        # Without saved counters the per-attempt facts are used instead, still once.
        bare = {key: value for key, value in row.items() if key not in ('reference_checks', 'reference_length_checks')}
        report = self.report('--results', self.file('bare.json', [bare]), status=integrity.EXIT_DIFFERENCE)
        self.assertEqual(report['results']['reference_length_checks'], dict(longer=1, shorter=0))

    def test_contradictory_length_counters_are_ignored(self):
        rows = [
            dict(reference_checks=dict(matched=1), reference_length_checks=dict(longer=1)),
            dict(reference_checks=dict(unverified=1), reference_length_checks=dict(longer=1, wider=1)),
            dict(reference_checks=dict(unverified=1), reference_length_checks=dict(shorter=-1)),
            dict(reference_checks=dict(unverified=1), reference_length_checks=[1]),
            dict(samples=[dict(reference='mismatch', reference_length='longer')]),
            dict(samples=[dict(reference='unverified', reference_length='sideways')]),
        ]
        report = self.report('--results', self.file('odd.json', dict(items=rows)), status=integrity.EXIT_DIFFERENCE)
        results = report['results']
        self.assertEqual(results['reference_length_checks'], dict(longer=0, shorter=0))
        self.assertEqual(results['length_inconsistent_rows'], len(rows))
        self.assertNotIn('results_length_differs', self.codes(report))
        self.assertEqual(self.finding(report, 'results_length_inconsistent')['rows'], len(rows))
        # The digest counters themselves are unchanged by the ignored length facts.
        self.assertEqual(results['reference_checks'], dict(matched=1, mismatch=1, unverified=4))

    def test_results_without_length_facts_keep_their_previous_verdicts(self):
        unverified = [dict(reference_checks=dict(unverified=2))]
        report = self.report('--results', self.file('u.json', unverified), status=integrity.EXIT_INSUFFICIENT)
        self.assertIn('results_unverified_only', self.codes(report))
        self.assertEqual(report['results']['unverified_without_length'], 2)
        self.assertIn('They prove neither a match nor a change', self.finding(report, 'results_unverified')['message'])
        saved = self.saved_test_output(BODY)
        report = self.report('--results', saved, status=integrity.EXIT_CONSISTENT)
        self.assertEqual(self.codes(report), ['results_matched'])


if __name__ == '__main__':
    unittest.main()
