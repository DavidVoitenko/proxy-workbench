"""Both offline billing inputs accept only complete anonymous exit counts."""
import json
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.providers import cost, trial
from tests.proxies.providers import test_provider_cost as fixture


def export(*, timed=False):
    data = fixture._make_export([{}, {}], rates={0: '3.50', 1: '2'})
    if timed:
        data.update(schema=trial.TIMED_EXPORT_SCHEMA, duration_ms=900_000,
                    trial_period=dict(start=fixture.TRIAL_START, end=fixture.TRIAL_END))
    return data


def add_counts(data):
    first, second = data['providers']
    first['exit_diversity'] = dict(observations=8, unique_exits=5, repeated_assignments=3)
    second['exit_diversity'] = dict(observations=0, unique_exits=0, repeated_assignments=0)
    first['exit_quality'] = dict(network=dict(mobile=1, hosting=1, residential=1, isp=1, unknown=1),
                                 denylist=dict(listed=1, not_listed=3, unknown=1))
    second['exit_quality'] = dict(network=dict(mobile=0, hosting=0, residential=0, isp=0, unknown=0),
                                  denylist=dict(listed=0, not_listed=0, unknown=0))


class TrialQualityCost(unittest.TestCase):
    setUp = fixture.ProviderCostTest.setUp
    _write_bytes = fixture.ProviderCostTest._write_bytes
    _write_json = fixture.ProviderCostTest._write_json
    _run_cli = fixture.ProviderCostTest._run_cli

    def compare(self, data):
        path, raw = self._write_json('trial.json', data)
        bills = fixture._bills_doc(raw, 2, [fixture._bill_entry(1), fixture._bill_entry(2, billed_usd='0.25')])
        bill_path, _ = self._write_json('bills.json', bills)
        code, stdout, stderr = self._run_cli(['--trial', str(path), '--bills', str(bill_path)])
        self.assertEqual((code, stderr), (0, ''))
        result = json.loads(stdout)
        self.assertEqual(result.pop('trial_export_sha256'), bills['trial_export_sha256'])
        return result

    def test_quality_does_not_change_the_cost_report_or_ranking(self):
        for timed in (False, True):
            with self.subTest(timed=timed):
                data = export(timed=timed)
                legacy = self.compare(data)
                add_counts(data)
                self.assertEqual(self.compare(data), legacy)
                for row in data['providers']:
                    del row['exit_quality']
                self.assertEqual(self.compare(data), legacy)

    def reject(self, data):
        with self.assertRaisesRegex(cost.Invalid, '^invalid_trial_counts$'):
            cost._validate_trial(data)

    def test_quality_requires_both_sections_and_diversity_for_every_provider(self):
        for timed in (False, True):
            data = export(timed=timed)
            add_counts(data)
            for row in data['providers']:
                for key in ('exit_quality', 'exit_diversity'):
                    with self.subTest(timed=timed, key=key), patch.dict(row):
                        del row[key]
                        self.reject(data)
                quality = row['exit_quality']
                for bad in (None, [], {}, dict(quality, address='private'), {'network': quality['network']},
                            {'denylist': quality['denylist']}, dict(quality, denylist=None)):
                    with self.subTest(timed=timed, bad=bad), patch.dict(row, exit_quality=bad):
                        self.reject(data)

    def test_each_group_counts_unique_exits_and_has_exact_integer_fields(self):
        data = export()
        add_counts(data)
        for row in data['providers']:
            for group, counts in row['exit_quality'].items():
                with self.subTest(group=group), patch.dict(counts, extra=0):
                    self.reject(data)
                for key in list(counts):
                    with self.subTest(group=group, key=key), patch.dict(counts):
                        del counts[key]
                        self.reject(data)
                value = counts['unknown']
                for bad in (bool(value), float(value), str(value), None, -1, value + 1, value + 3):
                    with self.subTest(group=group, bad=bad), patch.dict(counts, unknown=bad):
                        self.reject(data)
        with patch.dict(data['providers'][0]['exit_quality']['network'], mobile=-1, isp=3):
            self.reject(data)
