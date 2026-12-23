"""Re-bind deliberately inconsistent trial files so the CLI must check their contents."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import cost as provider_cost, trial as provider_trial
from tests.proxies.providers.test_provider_cost import _bill_entry, _bills_doc, _make_export


class ProviderCostBoundsTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.trial = _make_export([dict(passed=1), dict(passed=1)], sample=1, rates={0: '10'})

    def run_trial(self, trial, error=None, *, period=None, bill_start=None):
        raw = json.dumps(trial).encode()
        entries = [_bill_entry(i, billed_bytes=500000, billed_usd='0.012345') for i in (1, 2)]
        bills = _bills_doc(raw, 2, entries)
        if period:
            bills['trial_period'] = period
            for entry in entries:
                entry['bill_period'] = dict(period)
        if bill_start:
            entries[0]['bill_period']['start'] = bill_start
        src, invoice = self.home / 'secret-trial.json', self.home / 'secret-bill.json'
        src.write_bytes(raw)
        invoice.write_text(json.dumps(bills), encoding='utf-8')
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = provider_cost.main(['--trial', str(src), '--bills', str(invoice)])
        if error:
            self.assertEqual((code, out.getvalue(), json.loads(err.getvalue())), (2, '', {'error': error}))
        else:
            self.assertEqual((code, err.getvalue()), (0, ''))
            return json.loads(out.getvalue())

    def test_bad_types_and_missing_comparisons(self):
        for mutation in (
            lambda d: d.update(reliability=None),
            lambda d: d['reliability'].update(comparisons=[]),
            lambda d: d['reliability']['rows'][0].update(interval={'low': 0, 'high': 0}),
            lambda d: d['reliability']['rows'][0].update(warnings=[]),
            lambda d: d['reliability']['comparisons'][0].update(status={'secret': True}),
            lambda d: d['reliability']['comparisons'][0].update(higher='provider-1'),
            lambda d: d['reliability']['comparisons'][0].update(cautions=[]),
            lambda d: d['reliability']['comparisons'][0].update(status='no_data', reasons=['no_checks']),
            lambda d: d['reliability']['comparisons'][0].update(reasons=['periods_disjoint']),
        ):
            with self.subTest(line=mutation.__code__.co_firstlineno):
                doc = deepcopy(self.trial)
                mutation(doc)
                self.run_trial(doc, 'invalid_trial_reliability')
        self.run_trial(dict(self.trial, state=['secret']), 'invalid_trial')

    def test_periods_and_denominators(self):
        pair = self.trial['reliability']['comparisons'][0]
        pair.update(status='not_comparable', reasons=['periods_disjoint'])
        ranking = self.run_trial(self.trial)['ranking']
        self.assertEqual((ranking['state'], ranking['ordered']), ('not_comparable', []))
        self.assertIn('reliability_not_comparable', ranking['reasons'])
        self.run_trial(dict(self.trial, state='failed', incomplete=True), 'invalid_trial_counts')
        self.run_trial(dict(self.trial, progress=dict(total=1, checked=1, skipped=0)), 'invalid_trial_counts')
        mixed = _make_export([dict(passed=1, network=1), dict(passed=2)], sample=2)
        mixed['reliability']['comparisons'][0].update(status='overlap', reasons=[])
        self.run_trial(mixed, 'invalid_trial_reliability')

    def test_numeric_limits_and_canonical_rates(self):
        doc = _make_export([dict(passed=1, traffic_bytes=provider_trial.MAX_CHECK_BYTES), dict(passed=1)],
                           sample=1, rates={0: '100000', 1: '0.0000005'})
        self.assertEqual(self.run_trial(doc)['ranking']['state'], 'ranked')
        doc['providers'][0]['traffic_bytes'] += 1
        self.run_trial(doc, 'invalid_trial_counts')
        for change, code in (
            (dict(rate_usd_per_gb=10.0000001), 'invalid_trial_cost'),
            (dict(cost_usd=0.000010000001), 'invalid_trial_cost'),
            (dict(success_rate=0.9999999999), 'invalid_trial_counts'),
            (dict(latency_ms=dict(samples=1, median=10, p95=12)), 'invalid_trial_counts'),
        ):
            with self.subTest(change=change):
                doc = deepcopy(self.trial)
                doc['providers'][0].update(change)
                self.run_trial(doc, code)

    def test_explicit_trial_period_and_legacy_disclosure(self):
        period = dict(start='2026-12-15T23:59:59.999Z', end='2026-12-16T00:00:00.002Z')
        doc = dict(self.trial, schema='provider-trial-export/2', duration_ms=3, trial_period=period)
        timed = self.run_trial(doc, period=period)
        self.assertEqual(timed['trial']['period_source'], 'trial_export')
        self.assertEqual(timed['trial']['duration_ms'], 3)
        self.assertEqual(timed['trial']['period'], period)
        self.assertIn('Длительность 3 мс', provider_cost.html(timed))
        self.assertNotIn(period['start'], provider_cost.html(timed))
        legacy = self.run_trial(self.trial, period=period)
        self.assertEqual(legacy['trial']['period_source'], 'bills_only_unverified')
        self.assertIsNone(legacy['trial']['duration_ms'])
        self.assertIn('только в файле счетов', provider_cost.html(legacy))
        self.assertEqual(timed['ranking'], legacy['ranking'])
        self.assertEqual(timed['ranking']['state'], 'ranked')

        # Billing boundaries are independent of the trial declaration.
        shifted = self.run_trial(doc, period=period, bill_start='2026-12-16T00:00:00Z')
        first = shifted['providers'][0]
        self.assertEqual(first['bill']['gap_seconds'], 0.001)
        self.assertEqual(first['status'], 'uncertain')
        self.assertIsNone(first['actual']['cost_usd'])
        self.assertFalse(shifted['ranking']['ordered'])
        self.run_trial(doc, 'trial_period_mismatch', period=dict(period, end='2026-12-16T00:00:00.003Z'))
        self.run_trial(doc, 'trial_period_mismatch')
        for change in (
            dict(duration_ms=0), dict(duration_ms=True), dict(duration_ms=4), dict(duration_ms=3.0),
            dict(trial_period=dict(period, start=period['end'])),
            dict(trial_period=dict(period, account='secret')),
            dict(trial_period=dict(period, end='2026-12-16T00:00:00.0021Z')),
            dict(trial_period=dict(period, end='2026-12-16T00:00:00.002+00:00')),
        ):
            with self.subTest(change=change):
                self.run_trial(dict(doc, **change), 'invalid_trial_period', period=period)
        self.run_trial(dict(doc, schema='provider-trial-export/1'), 'invalid_trial')
        self.run_trial(dict(self.trial, schema='provider-trial-export/2'), 'invalid_trial')

    def test_export_time_precision_and_opt_in_are_strict(self):
        self.assertEqual(provider_trial._export_period(100.0001, 100.0019), (
            dict(start='1970-01-01T00:01:40.000Z', end='1970-01-01T00:01:40.001Z'), 1))
        for end in (None, float('nan'), 99, 100.0009):
            with self.assertRaises(personal.PersonalError):
                provider_trial._export_period(100.0001, end)
        # A new process has no cached trial and must never manufacture its dates.
        fresh = provider_trial.Trial(None)
        for value in (1, 'true', [], None):
            with self.assertRaisesRegex(personal.PersonalError, 'invalid_request'):
                fresh._export(dict(action='export', trial_id='secret', include_period=value))
        with self.assertRaisesRegex(personal.PersonalError, 'stale_trial'):
            fresh._export(dict(action='export', trial_id='secret', include_period=True))
