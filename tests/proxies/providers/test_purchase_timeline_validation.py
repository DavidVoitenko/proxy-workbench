"""Validate anonymous event projections independently of the export path."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.providers import purchase_acceptance as acceptance
from tests.proxies.providers import test_purchase_acceptance as fixture
from tests.proxies.providers.test_purchase_acceptance import NOW, OTHER, SECRET, URL


class PurchaseTimelineValidation(unittest.TestCase):
    setUp = fixture.PurchaseAcceptanceTests.setUp
    add = fixture.PurchaseAcceptanceTests.add
    observe = fixture.PurchaseAcceptanceTests.observe
    build = fixture.PurchaseAcceptanceTests.build

    def report(self, *observations):
        self.add('checked')
        self.add('empty', added=fixture.BOUGHT + 61)
        for at, status, target in observations:
            self.observe('checked', status, at, target=target)
        report = self.build()
        report['conditions']['include_timeline'] = True
        report['items'][0]['timeline'] = [dict(at=at, status=status) for at, status, _ in observations]
        report['items'][1]['timeline'] = []
        return report

    def invalid(self, report):
        with self.assertRaisesRegex(acceptance.AcceptanceError, '^invalid_report$'):
            acceptance.evaluate(report)

    def test_flag_and_every_item_must_agree_including_empty_history(self):
        report = self.report((NOW - .125, 'passed', URL))
        legacy = self.build()
        snapshot = deepcopy(report)
        with patch.object(acceptance, '_validate_timeline', side_effect=AssertionError):
            expected = acceptance.evaluate(legacy)
        self.assertEqual(acceptance.evaluate(report), expected)
        self.assertEqual(report, snapshot)
        for flag in (1, False, None, 'true', [], {}):
            with self.subTest(flag=flag), patch.dict(report['conditions'], include_timeline=flag):
                self.invalid(report)
        with patch.dict(report['conditions']):
            del report['conditions']['include_timeline']
            self.invalid(report)
        for item in report['items']:
            with patch.dict(item):
                del item['timeline']
                self.invalid(report)
        with patch.dict(report['items'][1], timeline=report['items'][0]['timeline']):
            self.invalid(report)

    def test_rejects_malformed_or_inconsistent_timeline_without_echoing_secrets(self):
        report = self.report((NOW - 60.5, 'blocked', URL), (NOW - 50, 'passed', URL),
                             (NOW - 40, 'proxy_timeout', URL), (NOW - 30, 'auth_failed', URL),
                             (NOW, 'unknown', URL))
        item = report['items'][0]
        events = item['timeline']
        self.assertFalse(acceptance.evaluate(report)['items'][0]['proof_of_fault'])
        for bad in (None, {}, tuple(events), events[:-1], events + [events[-1]], [None, *events[1:]],
                    [events[0], events[2], events[1], *events[3:]]):
            with self.subTest(bad=bad), patch.dict(item, timeline=bad):
                self.invalid(report)
        for index, changes in (
                (0, dict(origin=SECRET)), (1, dict(country='NL')), (2, dict(status=SECRET)),
                (0, dict(at=NOW - 61)), (1, dict(at=NOW - 49.75)), (2, dict(at=NOW - 41)),
                (4, dict(at=NOW + 1)), (4, dict(status='timeout')), (2, dict(status='proxy_error')),
                (1, dict(status=[])), (1, dict(at=True)), (1, dict(at=float('nan'))),
                (1, dict(at=float('inf'))), (2, dict(at=str(NOW - 40)))):
            with self.subTest(index=index), patch.dict(events[index], changes):
                self.invalid(report)
        for key in ('status', 'at'):
            with patch.dict(events[1]):
                del events[1][key]
                self.invalid(report)
        for changes in (dict(verdict='intermittent'), dict(failing_since=NOW - 30),
                        dict(access_failure_at=[NOW - 30, NOW - 40])):
            with patch.dict(item, changes):
                self.invalid(report)

    def test_equal_times_preserve_multiplicity_and_conclusive_order(self):
        report = self.report((NOW - 30, 'passed', URL), (NOW - 30, 'proxy_error', OTHER),
                             (NOW - 20, 'proxy_error', URL), (NOW - 20, 'proxy_error', OTHER))
        item = report['items'][0]
        self.assertEqual(item['access_failure_at'], [NOW - 30, NOW - 20, NOW - 20])
        result = acceptance.evaluate(report)['items'][0]
        self.assertFalse(result['proof_of_fault'])
        self.assertIn('conflicting_same_instant', result['reasons'])
        events = item['timeline']
        # The same counts and failure times, but a different failing_since.
        events[0], events[1] = events[1], events[0]
        self.invalid(report)

    def test_earlier_conflict_cannot_be_hidden_by_a_later_pass(self):
        report = self.report((NOW - 50, 'passed', URL), (NOW - 50, 'proxy_error', OTHER),
                             (NOW - 40, 'passed', URL), (NOW - 30, 'proxy_error', URL),
                             (NOW - 20, 'proxy_error', URL))
        result = acceptance.evaluate(report)['items'][0]
        self.assertIn('conflicting_same_instant', result['reasons'])
        self.assertFalse(result['proof_of_fault'])

    def test_timeline_does_not_upgrade_uncertain_evidence(self):
        report = self.report((NOW - 50, 'passed', URL), (NOW - 40, 'blocked', URL),
                             (NOW - 30, 'proxy_error', URL), (NOW - 20, 'proxy_error', URL))
        expected = acceptance.evaluate(self.build())
        self.assertIn('inconclusive_timing_unknown', expected['items'][0]['reasons'])
        self.assertEqual(acceptance.evaluate(report), expected)
