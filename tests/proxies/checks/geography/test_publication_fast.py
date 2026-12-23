"""The compact path must prove every row or yield to full admission."""
import dataclasses
import math
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base import admission as core
from proxy_workbench.proxies.checks.geography import geo


NOW = 1_800_000_000
SCOPE = core.Scope('public-base', 'fixture', 1)
ACCESS = core.Access('default', 1)
POLICY = core.Policy(protocol='all', min_success=.8)
CONTEXT = dict(published_at=NOW - 3, generation='sample')
ROW = dict(proxy='http://item.invalid:8080', collection_id=SCOPE.collection_id,
           profile_id=SCOPE.profile_id, profile_revision=SCOPE.profile_revision, network_id=SCOPE.network_id,
           access_id=ACCESS.access_id, access_revision=ACCESS.access_revision, checked_at=NOW - 5,
           valid_until=NOW + 20, min_target_reliability=1., reliability=1.)


def compact(rows, policy=POLICY, now=NOW):
    return core.current_publication(rows, SCOPE, ACCESS, policy, now, **CONTEXT)


class PublicationFast(unittest.TestCase):
    def assert_full_match(self, rows, policy=POLICY):
        status, deadlines = compact(rows, policy)
        reference = core.select(rows, SCOPE, ACCESS, policy, NOW, **CONTEXT)
        self.assertEqual(status, reference.as_status())
        self.assertEqual(deadlines, [item.valid_until for item in reference.admissions])
        self.assertTrue(all(type(value) is float for value in deadlines))

    def test_transport_success_does_not_override_an_explicit_failed_check(self):
        for recorded in (False, 0, 'false', None):
            with self.subTest(verdict=recorded):
                failed = dict(ROW, check_passed=recorded)
                self.assertIsNone(compact([ROW, failed]))
                self.assertFalse(core.admit(failed, SCOPE, ACCESS, POLICY, NOW).admitted)
        self.assert_full_match([ROW, dict(ROW, check_passed=True)])

    def test_deadlines_keep_order_duplicates_and_latest_expiry(self):
        rows = [dict(ROW, valid_until=NOW + offset) for offset in (35, 18, 901, .125, 35, 7)]
        self.assert_full_match(tuple(rows))
        rows[2]['valid_until'] = NOW + 2
        self.assert_full_match(rows)
        self.assertIsNone(compact(rows, now=NOW + .125))
        self.assertIsNone(compact(rows, now=NOW - 6))
        self.assertIsNone(compact([]))

    def test_last_row_requires_all_identity_fields_and_exact_integer_revisions(self):
        legacy = dataclasses.replace(POLICY, allow_missing_identity=True)
        for key in ('collection_id', 'profile_id', 'network_id', 'access_id', 'profile_revision', 'access_revision'):
            missing = dict(ROW)
            del missing[key]
            self.assertIsNone(compact([ROW, missing], legacy))
            for value in ('different', None, True, 1.0, 2):
                with self.subTest(key=key, value=value):
                    self.assertIsNone(compact([ROW, dict(ROW, **{key: value})], legacy))

    def test_ambiguous_clocks_never_produce_a_compact_verdict(self):
        for key in ('checked_at', 'valid_until'):
            missing = dict(ROW)
            del missing[key]
            self.assertIsNone(compact([ROW, missing]))
            for value in (None, True, str(NOW), math.inf, -math.inf, math.nan, 0, -1, 10**400):
                with self.subTest(key=key, value=value):
                    self.assertIsNone(compact([ROW, dict(ROW, **{key: value})]))
        self.assertIsNone(compact([dict(ROW, checked_at=NOW + 1)],
                                  dataclasses.replace(POLICY, future_tolerance_seconds=2)))
        self.assertIsNone(compact([dict(ROW, valid_until=NOW)]))
        self.assert_full_match([dict(ROW, checked_at=NOW)])

    def test_legacy_reliability_and_threshold_tolerance_follow_full_rule(self):
        legacy = dict(ROW)
        del legacy['min_target_reliability']
        self.assert_full_match([legacy, *(dict(ROW, min_target_reliability=x)
                                         for x in (1, .8, .8 - 5e-13, '0.85'))])
        for bad in (None, 'bad', .8 - 2e-12, 0, True, math.nan, math.inf, 1.01, 10**400):
            with self.subTest(value=bad):
                self.assertIsNone(compact([ROW, dict(ROW, min_target_reliability=bad)]))
        for change in (dict(error='failed'), dict(error_code='failed'), dict(reputation={'status': 'listed'}),
                       dict(reputation={'status': 'local_denied'})):
            self.assertIsNone(compact([ROW, dict(ROW, **change)]))

    def test_optional_filters_never_take_the_unrestricted_path(self):
        row = dict(ROW, country='DE', protocol='http', latency_ms=20, hosting=True)
        for settings in (dict(denied=frozenset({row['proxy']})), dict(protocol='https'),
                         dict(countries=frozenset({'FR'})),
                         dict(country_criterion=geo.CountryCriterion(exclude=('DE',))),
                         dict(exclude_hosting=True), dict(strict=True), dict(min_anonymity='elite'),
                         dict(max_latency_ms=10), dict(required_capabilities=frozenset({'udp'}))):
            with self.subTest(settings=settings):
                policy = dataclasses.replace(POLICY, **settings)
                self.assertFalse(core.admit(row, SCOPE, ACCESS, policy, NOW).admitted)
                self.assertIsNone(compact([row], policy))
        self.assert_full_match([row], dataclasses.replace(POLICY, countries=frozenset({'DE'}), protocol='http'))
        for key in ('deny_match', 'protocol_of', 'country_of', 'exit_country_of', 'hosting_of'):
            callback = Mock(side_effect=AssertionError('unexpected callback'))
            self.assertIsNone(compact([row], dataclasses.replace(POLICY, **{key: callback})))
            callback.assert_not_called()

    def test_ordinary_rows_avoid_per_row_policy_dispatch_and_the_second_deadline_pass(self):
        with patch.object(core, '_quality_reason', side_effect=AssertionError('full quality path')), \
                patch.object(core, 'max', create=True, side_effect=AssertionError('second pass')):
            summary, deadlines = compact([ROW] * 1000)
        self.assertEqual((summary['checked'], len(deadlines), summary['expires_at']), (1000, 1000, NOW + 20))
