"""Offline provider audit against real report construction with in-memory events."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import history
from proxy_workbench.proxies.providers import audit, report as provider_report
from tests.support.offline_guard import offline_network


NOW = 1_700_000_000
BOUGHT = NOW - 200
A, B = 'Alpha secret', 'Beta'
P, Q = 'a' * 24, 'b' * 24


def sample(events=(), *, size=6, profiles=(P,), cut=False):
    by_key = {}
    for key, status, at, profile in events:
        event = history._event(at, 'https://secret.invalid', profile, status, 15, None, 271)
        by_key.setdefault(key, []).append(event)
    rows = [(key, None, A, None, None, None, NOW - 400 if cut else None, group)
            for key, group in by_key.items()]
    with patch.object(history, '_rows', return_value=rows):
        return provider_report.build([object()], dict(providers=[A, B], profiles=list(profiles), sample=size),
                                     now=NOW)


class Audit(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = sample([('first', 'passed', NOW - 50, P), ('first', 'auth_failed', NOW - 40, P),
                            ('second', 'blocked', NOW - 30, Q), ('third', 'dns_error', NOW - 20, P),
                            ('fourth', 'target_unavailable', NOW - 10, Q)], profiles=[P, Q], cut=True)
        self.spec = dict(provider=A, ordered=6, purchased_at=BOUGHT, exclusive_batch=True)
        self.terms = dict(schema='provider-terms/1', providers=[self.spec])
        self.usage = dict(start=BOUGHT, end=NOW, uploaded_bytes=400_000_000, downloaded_bytes=600_000_000,
                          failed_bytes=175_000_000, billed_bytes=1_200_000_000, billed_usd='3.20',
                          rate_usd_per_gb='2.50')
        self.forecast = dict(days=30, sample_runs=2, sample_bytes=1000000000, runs=8, per_gb='2.25',
                             per_ip='1.50', unlimited='10')

    def result(self):
        return audit.build(self.data, self.terms, now=NOW)['providers'][0]

    def test_pooled_logins_are_not_summed_across_attempts_or_profiles(self):
        row = self.result()
        self.assertEqual(row['unsampled_entries'], 2)
        self.assertIsNone(row['entries_with_proxy_error'])
        self.assertEqual(row['sample']['errors'], dict(proxy=1, network=1, site=1, other=1))
        self.assertEqual(row['sample']['state'], 'proxy_errors_observed')
        self.assertEqual(row['profiles'][1]['state'], 'inconclusive')
        self.assertEqual(row['sample']['response_body_bytes'], 5 * 271)
        self.assertTrue(row['sample']['truncated'])
        self.assertEqual(row['sample']['shortfall'], 7)
        self.assertNotIn('usage', row)

    def test_exact_error_count_requires_explicit_batch_and_one_check_per_access(self):
        self.data = sample([('first', 'proxy_error', NOW, P), ('second', 'blocked', NOW, P)])
        self.assertEqual(self.result()['entries_with_proxy_error'], 1)
        self.spec.pop('exclusive_batch')
        self.assertIsNone(self.result()['entries_with_proxy_error'])
        self.assertIsNone(self.result()['unsampled_entries'])
        self.spec.update(provider=B, exclusive_batch=True)
        missing = self.result()
        self.assertEqual(missing['provider_index'], 2)
        self.assertEqual(missing['sample']['state'], 'no_observations')
        self.assertIsNone(missing['entries_with_proxy_error'])
        self.assertEqual(missing['unsampled_entries'], 6)

    def test_purchase_boundary_and_report_order(self):
        self.spec['purchased_at'] = NOW - 25
        row = self.result()
        self.assertEqual(row['sample']['state'], 'overlaps_purchase')
        self.assertIsNone(row['unsampled_entries'])
        self.spec['purchased_at'] = NOW
        self.assertEqual(self.result()['sample']['state'], 'before_purchase')
        self.terms['providers'].insert(0, dict(self.spec, provider=B))
        result = audit.build(self.data, self.terms, now=NOW)
        self.assertEqual([x['provider_index'] for x in result['providers']], [1, 2])

    def test_deadlines_and_strict_refund_cap_are_not_eligibility_decisions(self):
        self.spec.update(usage=self.usage, refund_until=NOW, refund_max_bytes=self.usage['billed_bytes'],
                         renewal_at=NOW + 3600)
        row = self.result()
        self.assertTrue(row['refund_until']['reached'])
        self.assertEqual(row['renewal_at']['seconds_left'], 3600)
        self.assertEqual(row['refund_traffic']['state'], 'at_or_above')
        self.spec['refund_until'] -= 1
        self.assertEqual(self.result()['refund_traffic']['state'], 'unknown')
        self.spec.update(refund_until=NOW, refund_max_bytes=2_000_000_000)
        self.assertEqual(self.result()['refund_traffic']['state'], 'below_at_period_end')
        self.usage['start'] += 1
        self.assertEqual(self.result()['refund_traffic']['state'], 'unknown')

    def test_real_gateway_counters_are_separate_from_saved_response_bodies(self):
        self.spec.update(usage=self.usage)
        bill = self.result()['usage']
        self.assertEqual((bill['gateway_bytes'], bill['billed_minus_gateway_bytes']), (10**9, 200_000_000))
        self.assertEqual(bill['difference_percent'], '20.00')
        self.assertEqual((bill['gateway_at_rate_usd'], bill['billed_volume_at_rate_usd']), ('2.5', '3'))
        self.assertEqual((bill['failed_at_rate_usd'], bill['bill_minus_gateway_cost_usd']), ('0.4375', '0.7'))
        self.usage.update(billed_bytes=500_000_000, billed_usd='1.25')
        self.assertEqual(self.result()['usage']['bill_minus_gateway_cost_usd'], '-1.25')
        self.assertEqual(self.result()['usage']['difference_percent'], '-50.00')

    def test_absent_and_zero_fields_are_distinct(self):
        self.spec['usage'] = dict(start=BOUGHT, end=NOW, uploaded_bytes=0, downloaded_bytes=0, billed_bytes=9)
        bill = self.result()['usage']
        self.assertIsNone(bill['difference_percent'])
        self.assertIsNone(bill['failed_bytes'])
        self.assertNotIn('gateway_at_rate_usd', bill)
        self.spec['usage'].update(failed_bytes=0, rate_usd_per_gb=0)
        self.assertEqual(self.result()['usage']['failed_at_rate_usd'], '0')

    def test_forecast_includes_retries_once_and_preserves_a_tie(self):
        self.spec['forecast'] = self.forecast
        plan = self.result()['forecast']
        self.assertEqual((plan['projected_bytes'], plan['runs_per_gb']), (4_000_000_000, 2))
        self.assertEqual(plan['costs_usd'], dict(per_gb='9', per_ip='9', unlimited='10'))
        self.assertEqual(plan['lowest_cost_plans'], ['per_gb', 'per_ip'])
        self.spec['forecast'] = dict(days=7, sample_runs=3, sample_bytes=1, runs=2, per_gb='0.000001')
        plan = self.result()['forecast']
        self.assertEqual(plan['projected_bytes'], 1)
        self.assertEqual(plan['costs_usd'], {'per_gb': '0.000000000000001'})
        self.assertEqual(plan['lowest_cost_plans'], [])

    def test_invalid_money_unrelated_periods_and_unbounded_counts_are_rejected(self):
        for spec in (dict(ordered=3), dict(provider='Other'), dict(ordered=False), dict(purchased_at=NOW+1),
                     dict(usage=dict(self.usage, start=BOUGHT-1)), dict(usage=dict(self.usage, end=NOW+1)),
                     dict(usage=dict(self.usage, failed_bytes=10**9+1)), dict(usage=dict(self.usage, billed_bytes=-1)),
                     dict(usage=dict(self.usage, billed_usd=1.1)), dict(forecast=dict(self.forecast, per_ip='1e12')),
                     dict(forecast=dict(self.forecast, per_gb='0.0000001')), dict(renewal_at=BOUGHT), dict(raw='secret'),
                     dict(forecast=dict(self.forecast, sample_bytes=0)), dict(forecast=dict(self.forecast, days=0))):
            with self.subTest(spec=spec), self.assertRaises(audit.Invalid):
                audit.build(self.data, dict(self.terms, providers=[dict(self.spec, **spec)]), now=NOW)

    def test_reject_malformed_or_inconsistent_report(self):
        for field, value in (('observations', True), ('accesses', 0), ('provider', B), ('oldest_at', NOW+1),
                             ('passed', 900), ('shortfall', None), ('traffic_bytes', -1), ('errors', {})):
            data = deepcopy(self.data)
            data['rows'][0][field] = value
            with self.subTest(field=field), self.assertRaises(audit.Invalid):
                audit.build(data, self.terms, now=NOW)
        data = deepcopy(self.data)
        data['totals'][0]['traffic_bytes'] += 1
        with self.assertRaises(audit.Invalid):
            audit.build(data, self.terms, now=NOW)
        with self.assertRaises(audit.Invalid):
            audit.build(self.data, self.terms, now=NOW-1)

    def files(self):
        self.spec.update(usage=self.usage, forecast=self.forecast, renewal_at=NOW + 300, refund_until=NOW,
                         refund_max_bytes=10**9)
        self.report = self.home / 'secret-report.json'
        self.terms_file = self.home / 'terms.json'
        self.report.write_text(json.dumps(self.data))
        self.terms_file.write_text(json.dumps(self.terms))
        return ['--report', str(self.report), '--terms', str(self.terms_file)]

    def test_real_cli_json_and_html_contain_no_input_labels_urls_or_credentials(self):
        paths = self.files()
        out, page = self.home / 'audit.json', self.home / 'print.html'
        proc = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.provider_audit', *paths,
                               '--output', str(out), '--html', str(page)], text=True, capture_output=True,
                              cwd=Path(__file__).resolve().parents[3], timeout=15)
        self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (0, '', ''))
        self.assertEqual(json.loads(out.read_text())['schema'], 'provider-audit/1')
        text = page.read_text(encoding='utf-8')
        self.assertIn('0.4375', text)
        self.assertIn('Провайдер №1', text)
        for word in ('secret', 'Alpha', P, Q, '://', '<script', 'first', str(self.home)):
            self.assertNotIn(word, text + out.read_text())

    def test_no_overwrites_duplicates_remote_paths_oversize_or_argument_echo(self):
        paths = self.files()
        before = self.report.read_bytes()
        first = self.home / 'absent'
        def reject(*args):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                self.assertEqual(audit.main([*paths, *args]), 2)
            self.assertEqual(out.getvalue(), '')
            self.assertNotIn('secret', err.getvalue())
            self.assertEqual(list(json.loads(err.getvalue())), ['error'])
        reject('--output', str(first), '--html', str(self.report))
        reject('--output', str(first), '--html', str(first))
        reject('--report', 'https://secret.invalid/signed')
        reject('--terms', '//secret/path')
        reject('--secret')
        self.assertFalse(first.exists())
        self.assertEqual(before, self.report.read_bytes())
        for data in ('{"schema":1,"schema":2}', ' ' * 32769, 'NaN'):
            self.terms_file.write_text(data)
            reject()
