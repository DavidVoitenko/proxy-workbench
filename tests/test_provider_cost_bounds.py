"""Re-bind deliberately inconsistent trial files so the CLI must check their contents."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest

from proxy_workbench import provider_cost, provider_trial
from tests.test_provider_cost import _bill_entry, _bills_doc, _make_export


class ProviderCostBoundsTest(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.trial = _make_export([dict(passed=1), dict(passed=1)], sample=1, rates={0: '10'})

    def run_trial(self, trial, error=None):
        raw = json.dumps(trial).encode()
        entries = [_bill_entry(i, billed_bytes=500000, billed_usd='0.012345') for i in (1, 2)]
        bills = _bills_doc(raw, 2, entries)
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
