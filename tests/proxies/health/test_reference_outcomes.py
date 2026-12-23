"""Read stored integrity evidence without running a check or resolving an endpoint."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from proxy_workbench.base import http_outcomes as outcomes
from proxy_workbench.proxies.health import local_failures
from tests.support.offline_guard import offline_network


MATCH = dict(ok=True, status=200, reference='matched', outcome='passed')
CHANGE = dict(ok=False, status=200, reference='mismatch', error='HASH_MISMATCH', outcome='hash_mismatch')
UNKNOWN = dict(ok=False, error='ReadTimeout', reference='unverified')
LONGER = dict(ok=False, status=200, reference='unverified', reference_length='longer',
              error='BODY_TOO_LARGE', outcome='response_limit')
SHORTER = dict(ok=False, status=200, exact_length='shorter', error='BODY_TOO_SMALL', outcome='assertion')


class ReferenceOutcomes(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])

    def check(self, row, state):
        before = deepcopy(row)
        self.assertEqual(outcomes.reference_state(row), state)
        for key in outcomes.REFERENCE_FILTERS:
            self.assertIs(outcomes.matches(row, key), key == 'reference_' + state)
        self.assertEqual(row, before)

    def test_compact_counts_and_precedence(self):
        self.check({}, '')
        self.check(dict(reference_checks=dict(matched=0, mismatch=0)), '')
        self.check(dict(reference_checks=dict(matched=2)), 'matched')
        self.check(dict(reference_checks=dict(unverified=1)), 'unverified')
        self.check(dict(reference_checks=dict(matched=2, unverified=1)), 'unverified')
        self.check(dict(reference_checks=dict(matched=1, mismatch=1, unverified=2)), 'changed')
        for field in ('reference_length_checks', 'length_checks'):
            for direction in ('longer', 'shorter'):
                self.check(dict(reference_checks=dict(unverified=2), **{field: {direction: 1}}), 'changed')

    def test_impossible_aggregate_counts_do_not_prove_a_verdict(self):
        for bad in (None, [], 1, dict(matched=True), dict(matched=1.0), dict(mismatch=-1),
                    dict(matched=1, other=0), dict(mismatch='1'), dict(matched=2**53)):
            self.check(dict(reference_checks=bad), 'unverified')
        for bad in (None, [], dict(longer=2), dict(shorter=-1), dict(longer=True),
                    dict(shorter=1.0), dict(sideways=1), dict(longer=1, shorter=1)):
            self.check(dict(reference_checks=dict(unverified=1), reference_length_checks=bad), 'unverified')
        self.check(dict(reference_length_checks=dict(longer=1)), 'unverified')
        self.check(dict(reference_checks=dict(matched=1), reference_length_checks=dict(shorter=1)), 'unverified')
        self.check(dict(requests=1, reference_checks=dict(matched=1, mismatch=1)), 'unverified')

    def test_attempts_only_and_equal_length_without_digest(self):
        self.check(dict(samples=[dict(ok=True, status=200), dict(ok=False, error='BODY_TOO_LARGE')]), '')
        self.check(dict(samples=[dict(ok=True, status=200, exact_length='matched')]), 'unverified')
        self.check(dict(samples=[MATCH]), 'matched')
        self.check(dict(samples=[MATCH, UNKNOWN]), 'unverified')
        self.check(dict(samples=[MATCH, CHANGE, UNKNOWN]), 'changed')
        self.check(dict(samples=[dict(ok=False, error='HASH_MISMATCH')]), 'changed')
        self.check(dict(samples=[dict(ok=False, status=200, error='JSON_ASSERT', reference='matched')]), 'matched')
        self.check(dict(samples=[LONGER]), 'changed')
        self.check(dict(samples=[SHORTER]), 'changed')

    def test_contradictions_and_duplicate_attempts(self):
        for sample in (dict(MATCH, ok=1), dict(CHANGE, ok=True), dict(UNKNOWN, reference='mismatch'),
                       dict(LONGER, status=503), dict(LONGER, budget_limited=True),
                       dict(LONGER, reference='matched'), dict(SHORTER, reference_length='shorter'),
                       dict(SHORTER, exact_length=[]), dict(MATCH, reference=None)):
            self.check(dict(samples=[sample]), 'unverified')
        same = dict(target=0, attempt=1)
        self.check(dict(samples=[dict(MATCH, **same), dict(CHANGE, **same)]), 'unverified')
        self.check(dict(samples=[CHANGE], reference_checks=dict(matched=1)), 'unverified')
        self.check(dict(samples=[MATCH], reference_checks=dict(mismatch=1)), 'unverified')
        self.check(dict(samples=[LONGER], reference_checks=dict(unverified=1),
                        reference_length_checks=dict(shorter=1)), 'unverified')
        self.check(dict(samples=[LONGER], reference_checks=dict(unverified=1),
                        reference_length_checks=dict(longer=1)), 'changed')

    def test_existing_attempt_filters_keep_their_contract(self):
        self.assertEqual(outcomes.REFERENCE_FILTERS, ('reference_matched', 'reference_changed', 'reference_unverified'))
        for key in outcomes.REFERENCE_FILTERS:
            self.assertIn(key, outcomes.QUICK_FILTERS)
            self.assertNotIn(key, outcomes.ATTEMPT_FILTERS)
            self.assertNotIn(key, local_failures.FILTERS)
        self.assertTrue(outcomes.matches(dict(samples=[CHANGE]), 'hash_mismatch'))
        self.assertFalse(outcomes.matches(dict(samples=[SHORTER]), 'hash_mismatch'))
        self.assertTrue(outcomes.matches(dict(outcomes={'forbidden': 1}), 'blocked'))

    def test_compact_attempt_projections_and_ordinary_rows(self):
        with patch.object(outcomes, '_reference_attempts', side_effect=AssertionError('unexpected parsing')), \
                patch.object(outcomes, 'Counter', side_effect=AssertionError('unexpected counters')):
            for samples in (None, [], [None, {}, dict(ok=True, status=200)],
                            [dict(error='ReadTimeout', ok=False), dict(error='BODY_TOO_SMALL', ok=False)]):
                self.check(dict(samples=samples, outcomes={'passed': 1}), '')
        for attempts in ([], [MATCH], [dict(ok=True, status=200)]):
            self.check(dict(reference_checks=dict(matched=2), samples=attempts), 'matched')
            self.check(dict(reference_checks=dict(matched=1, mismatch=1), samples=attempts), 'changed')
        self.check(dict(reference_checks=dict(matched=2), samples=[CHANGE]), 'unverified')
