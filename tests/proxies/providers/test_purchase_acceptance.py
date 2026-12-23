"""Synthetic offline tests for opt-in purchase batch acceptance summary."""
from contextlib import closing
import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.network import facts as network_facts
from proxy_workbench.proxies.own import desk as personal, check as personal_check, history
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.proxies.providers import purchase_acceptance, purchase_denylist, purchase_history
from proxy_workbench.base import secrets
from tests.support.offline_guard import offline_network


NOW = 1_800_000_000
BOUGHT = NOW - 3 * history.DAY
URL = 'https://service.invalid/ready'
OTHER = 'https://shop.invalid/cart?q=1'
HTTP_URL = 'http://service.invalid/plain'
PROVIDER = 'Synthetic-Provider'
SECRET = 'Synthetic-Secret-Value'
LOGIN = 'Synthetic-Login-Name'
NOTE = 'Synthetic-Note-Text'
ENDPOINT_IPV4 = 'http://192.0.2.5:8080'
ENDPOINT_OTHER = 'http://198.51.100.12:8080'
ENDPOINT_HOST = 'http://proxy.example.invalid:8080'

FACTS_PRIMARY = """network,asn,as_name,network_type,as_type,is_residential
192.0.2.0/25,64496,Private-Org,residential,isp,true
192.0.2.128/25,64497,Private-Org,hosting,hosting,
198.51.100.0/24,64498,Private-Org,mobile,isp,
"""

FACTS_SECONDARY = """network,asn,as_name,network_type,as_type,is_residential
192.0.2.0/25,64496,Private-Other,hosting,hosting,
192.0.2.128/25,64497,Private-Other,hosting,hosting,
198.51.100.0/24,64498,Private-Other,mobile,isp,
"""


class PurchaseAcceptanceTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(socket, 'getaddrinfo', side_effect=AssertionError('unexpected DNS')))
        self.enterContext(patch.object(socket.socket, 'connect', side_effect=AssertionError('unexpected connect')))
        self.enterContext(patch.object(socket.socket, 'connect_ex', side_effect=AssertionError('unexpected connect_ex')))
        self.enterContext(patch.object(personal_check, 'check_one', side_effect=AssertionError('unexpected check')))
        self.conn = self.enterContext(closing(personal._connect(':memory:')))
        self.ep_res = db.endpoint_id(ENDPOINT_IPV4)
        self.ep_mob = db.endpoint_id(ENDPOINT_OTHER)
        self.ep_host = db.endpoint_id(ENDPOINT_HOST)
        self.conn.execute("INSERT INTO endpoints VALUES(?, ?)", (self.ep_res, ENDPOINT_IPV4))
        self.conn.execute("INSERT INTO endpoints VALUES(?, ?)", (self.ep_mob, ENDPOINT_OTHER))
        self.conn.execute("INSERT INTO endpoints VALUES(?, ?)", (self.ep_host, ENDPOINT_HOST))

    def add(self, key, *, added=BOUGHT + 60, endpoint=None, provider=PROVIDER, expires='2030-01-31',
            revision=1, rotated=None):
        self.conn.execute(
            "INSERT INTO accesses VALUES(?, ?, 'basic', ?, ?, ?, ?)",
            (key, endpoint or self.ep_res, f'vault:{SECRET}-{key}', revision, added, rotated),
        )
        self.conn.execute(
            "INSERT INTO personal(id, revision, provider, note, expires, limit_mb) VALUES(?, ?, ?, ?, ?, 0)",
            (key, revision, provider, NOTE, expires),
        )

    def observe(self, key, status, at, *, target=URL, country=None, traffic=0, revision=1):
        self.assertTrue(history.record(
            self.conn, key, revision, target, status, 12, at, country=country, traffic_bytes=traffic,
        ))

    def build(self, *, now=NOW, public_conn=None, denylist_path=None, **fields):
        request = dict(
            provider=PROVIDER,
            purchased_from=BOUGHT,
            purchased_until=BOUGHT + 3600,
            checks_from=BOUGHT,
            checks_until=now,
            refund_until=now + 2 * history.DAY,
        )
        request.update(fields)
        return purchase_history.build(
            {'session': self.conn},
            request,
            now=now,
            public_conn=public_conn,
            denylist_path=denylist_path,
        )

    def assert_invariants(self, report):
        acc = report['acceptance_summary']
        self.assertEqual(acc['schema'], purchase_acceptance.SCHEMA)
        self.assertEqual(acc['generated_at'], report['generated_at'])
        summary = acc['summary']
        self.assertEqual(summary['items'], len(report['items']))
        self.assertEqual(len(acc['items']), len(report['items']))
        self.assertEqual(sum(summary[s] for s in purchase_acceptance.STATUSES), summary['items'])
        self.assertEqual(
            [item['item'] for item in acc['items']],
            [item['item'] for item in report['items']],
        )
        for name, block in acc['by_check_type'].items():
            self.assertIn(name, purchase_acceptance.CHECK_TYPES)
            self.assertEqual(sum(block[s] for s in purchase_acceptance.STATUSES), summary['items'])
        recheck_items = [entry['item'] for entry in acc['items'] if entry['recheck']['needed']]
        self.assertEqual(acc['recheck']['items'], recheck_items)
        self.assertEqual(summary['recheck_needed'], len(recheck_items))
        self.assertEqual(acc['recheck']['needed'], bool(recheck_items))
        for name, check_recheck in acc['recheck']['by_check_type'].items():
            expected_items = [
                entry['item'] for entry in acc['items']
                if entry['checks'][name]['needs_recheck']
            ]
            self.assertEqual(check_recheck['items'], expected_items)
            self.assertEqual(check_recheck['recheck_needed'], len(expected_items))

    def test_opt_in_backward_compatibility_and_strict_validation(self):
        self.add('a1')
        self.observe('a1', 'passed', NOW - 60, country='NL')
        with patch.object(purchase_acceptance, 'evaluate', side_effect=AssertionError('unexpected evaluate')):
            baseline = self.build()
            explicit_false = self.build(acceptance_summary=False)
        self.assertEqual(baseline, explicit_false)
        self.assertNotIn('acceptance_summary', baseline)
        self.assertNotIn('acceptance_summary', baseline['conditions'])
        self.assertNotIn('acceptance_stale_hours', baseline['conditions'])

        for bad in (None, 0, 1, 'true', [], {}):
            with self.subTest(acceptance_summary=bad), self.assertRaisesRegex(
                purchase_history.PurchaseError, '^invalid_request$'
            ):
                self.build(acceptance_summary=bad)

        with self.assertRaisesRegex(purchase_history.PurchaseError, '^invalid_request$'):
            self.build(acceptance_stale_hours=12)
        with self.assertRaisesRegex(purchase_history.PurchaseError, '^invalid_request$'):
            self.build(acceptance_summary=False, acceptance_stale_hours=12)

        for bad_hours in (0, -1, True, 1.5, '24', purchase_acceptance.MAX_STALE_HOURS + 1):
            with self.subTest(acceptance_stale_hours=bad_hours), self.assertRaisesRegex(
                purchase_history.PurchaseError, '^invalid_interval$'
            ):
                self.build(acceptance_summary=True, acceptance_stale_hours=bad_hours)

    def test_separates_sufficient_disputed_stale_missing_and_order_mismatch(self):
        # 1. sufficient: fresh working + matching HTTPS country (inclusive boundary NOW - DAY)
        self.add('sufficient', added=BOUGHT + 1)
        self.observe('sufficient', 'passed', NOW - history.DAY, country='NL')

        # 2. stale working: older than 24h
        self.add('stale_ok', added=BOUGHT + 2)
        self.observe('stale_ok', 'passed', NOW - history.DAY - 1, country='NL')

        # 3. stale fault_confirmed: two old failures require fresh recheck, not proof of fault
        self.add('stale_fault', added=BOUGHT + 3)
        self.observe('stale_fault', 'proxy_error', NOW - history.DAY - 20)
        self.observe('stale_fault', 'connect_refused', NOW - history.DAY - 10)

        # 4. disputed: same-timestamp conflict even with fault_confirmed verdict
        self.add('same_instant', added=BOUGHT + 4)
        self.observe('same_instant', 'passed', NOW - 100, target=URL, country='NL')
        self.observe('same_instant', 'auth_failed', NOW - 100, target=OTHER)

        # 5. disputed: trailing inconclusive after two failures
        self.add('trailing_site', added=BOUGHT + 5)
        self.observe('trailing_site', 'proxy_error', NOW - 300)
        self.observe('trailing_site', 'proxy_timeout', NOW - 200)
        self.observe('trailing_site', 'blocked', NOW - 100)

        # 6. disputed: single unconfirmed failure
        self.add('unconfirmed', added=BOUGHT + 6)
        self.observe('unconfirmed', 'proxy_timeout', NOW - 50)

        # 7. disputed: intermittent
        self.add('intermittent', added=BOUGHT + 7)
        self.observe('intermittent', 'proxy_error', NOW - 80)
        self.observe('intermittent', 'passed', NOW - 40, country='NL')

        # 8. disputed: site failures only (never proof of fault)
        self.add('site_only', added=BOUGHT + 8)
        self.observe('site_only', 'blocked', NOW - 50)
        self.observe('site_only', 'verification_required', NOW - 40)

        # 9. disputed: fresh working but truncated history
        self.add('truncated', added=BOUGHT + 9)
        for i in range(history.MAX_HISTORY + 2):
            self.observe('truncated', 'passed', NOW - 1000 + i, country='NL')

        # 10. disputed: fresh working after undated credential rotation
        self.add('rotated_undated', added=BOUGHT + 10, revision=2, rotated=None)
        self.observe('rotated_undated', 'passed', NOW - 30, country='NL', revision=2)

        # 11. missing: unchecked
        self.add('unchecked', added=BOUGHT + 11)

        # 12. missing: fresh working HTTP-only check when country was requested
        self.add('http_no_country', added=BOUGHT + 12)
        self.observe('http_no_country', 'passed', NOW - 30, target=HTTP_URL)

        # 13. order_mismatch: fresh confirmed proxy fault across distinct timestamps
        self.add('fault', added=BOUGHT + 13)
        self.observe('fault', 'proxy_error', NOW - 60)
        self.observe('fault', 'connect_refused', NOW - 30)

        # 14. order_mismatch: fresh working with wrong HTTPS exit country
        self.add('wrong_country', added=BOUGHT + 14)
        self.observe('wrong_country', 'passed', NOW - 20, country='US')

        # 15. order_mismatch (needs recheck): mixed exit countries NL + US
        self.add('mixed_country', added=BOUGHT + 15)
        self.observe('mixed_country', 'passed', NOW - 40, country='NL')
        self.observe('mixed_country', 'passed', NOW - 20, country='US')

        self.conn.execute('PRAGMA query_only=ON')
        report = self.build(country='NL', acceptance_summary=True)
        self.assert_invariants(report)
        acc = report['acceptance_summary']

        by_item = {entry['item']: entry for entry in acc['items']}
        expected_statuses = {
            1: ('sufficient', False, False, True, False),
            2: ('stale', False, False, False, True),
            3: ('stale', False, False, False, True),
            4: ('disputed', False, False, False, True),
            5: ('disputed', False, False, False, True),
            6: ('disputed', False, False, False, True),
            7: ('disputed', False, False, False, True),
            8: ('disputed', False, False, False, True),
            9: ('disputed', False, False, False, False),
            10: ('disputed', False, False, False, True),
            11: ('missing', False, False, False, True),
            12: ('missing', False, False, False, True),
            13: ('order_mismatch', True, True, True, False),
            14: ('order_mismatch', False, True, True, False),
            15: ('order_mismatch', False, True, False, True),
        }
        for num, (status, fault, mismatch, sufficient, recheck) in expected_statuses.items():
            row = by_item[num]
            self.assertEqual(
                (row['status'], row['proof_of_fault'], row['order_mismatch'],
                 row['evidence_sufficient'], row['recheck']['needed']),
                (status, fault, mismatch, sufficient, recheck),
                f'item {num}: {row}',
            )

        self.assertEqual(by_item[3]['checks']['availability']['reasons'],
                         ['checks_stale', 'stale_fault_requires_recheck'])
        self.assertIn('conflicting_same_instant', by_item[4]['checks']['availability']['reasons'])
        self.assertIn('trailing_inconclusive_after_failures', by_item[5]['checks']['availability']['reasons'])
        self.assertIn('site_failures_only', by_item[8]['checks']['availability']['reasons'])
        self.assertEqual(by_item[9]['checks']['availability']['reasons'], ['history_truncated'])
        self.assertEqual(by_item[10]['checks']['availability']['reasons'], ['credentials_rotation_undated'])
        self.assertEqual(by_item[12]['checks']['country']['reasons'], ['exit_country_unrecorded'])
        self.assertEqual(by_item[13]['checks']['availability']['reasons'], ['access_fault_confirmed'])
        self.assertEqual(by_item[14]['checks']['country']['reasons'], ['exit_country_mismatch'])
        self.assertEqual(by_item[15]['checks']['country']['reasons'], ['exit_country_mixed_mismatch'])

        self.assertEqual(acc['summary'], dict(
            items=15, sufficient=1, disputed=7, stale=2, missing=2, order_mismatch=3,
            proof_of_fault=1, evidence_sufficient=3, recheck_needed=11,
        ))
        self.assertEqual(acc['recheck']['status'], 'recommended')
        self.assertIs(acc['recheck']['before_refund_deadline'], True)
        self.assertEqual(acc['recheck']['by_check_type']['availability']['recheck_needed'], 9)
        # The undated credential change also makes the saved country uncertain.
        self.assertEqual(acc['recheck']['by_check_type']['country']['recheck_needed'], 9)
        self.assertFalse(by_item[10]['checks']['country']['proves_exit'])

    def test_fault_requires_two_recent_distinct_times_and_no_later_target_error(self):
        for index, key in enumerate(('old_and_new', 'at_cutoff', 'same', 'later_site',
                                     'recovered', 'simultaneous', 'later_unknown'), 1):
            self.add(key, added=BOUGHT + index)
        self.observe('old_and_new', 'proxy_error', NOW - history.DAY - 1)
        self.observe('old_and_new', 'proxy_timeout', NOW - 1)
        self.observe('at_cutoff', 'proxy_error', NOW - history.DAY)
        self.observe('at_cutoff', 'proxy_timeout', NOW - 1)
        self.observe('same', 'proxy_error', NOW - 1)
        self.observe('same', 'proxy_timeout', NOW - 1, target=OTHER)
        self.observe('later_site', 'passed', NOW - 100)
        self.observe('later_site', 'service_error', NOW - 5)
        self.observe('recovered', 'proxy_error', NOW - 100)
        self.observe('recovered', 'passed', NOW - 50)
        self.observe('recovered', 'proxy_error', NOW - 1)
        self.observe('simultaneous', 'proxy_error', NOW - 100)
        self.observe('simultaneous', 'passed', NOW - 10)
        self.observe('simultaneous', 'auth_required', NOW - 10, target=OTHER)
        self.observe('later_unknown', 'proxy_error', NOW - 100)
        self.observe('later_unknown', 'auth_failed', NOW - 50)
        self.observe('later_unknown', 'network_down', NOW - 10)
        report = self.build(acceptance_summary=True)
        self.assertEqual(report['items'][0]['verdict'], 'fault_confirmed')
        for summary in (report['acceptance_summary'], purchase_acceptance.evaluate(report)):
            self.assertEqual(summary['summary']['proof_of_fault'], 1)
            self.assertEqual(summary['recheck']['items'], [1, 3, 4, 5, 6, 7])
            self.assertTrue(summary['items'][1]['proof_of_fault'])
            self.assertIn('single_recent_access_failure', summary['items'][0]['reasons'])
            self.assertIn('site_failures_present', summary['items'][3]['reasons'])
            self.assertIn('conflicting_same_instant', summary['items'][5]['reasons'])
            self.assertIn('inconclusive_outcomes', summary['items'][6]['reasons'])

    def test_simultaneous_target_error_does_not_confirm_access_failure(self):
        self.add('tied')
        self.observe('tied', 'proxy_error', NOW - 60)
        self.observe('tied', 'proxy_timeout', NOW - 30)
        self.observe('tied', 'service_error', NOW - 30, target=OTHER)
        report = self.build(acceptance_summary=True)
        for summary in (report['acceptance_summary'], purchase_acceptance.evaluate(report)):
            item, = summary['items']
            self.assertEqual(item['status'], 'disputed')
            self.assertFalse(item['proof_of_fault'])
            self.assertIn('site_failures_present', item['reasons'])
            self.assertTrue(item['recheck']['needed'])

    def test_country_freshness_is_independent_of_latest_success(self):
        old = NOW - 3601
        for index, key in enumerate(('old_wrong', 'old_pass', 'wrong_then_match', 'match_then_wrong',
                                     'missing', 'conflict', 'unmeasured', 'cutoff'), 1):
            self.add(key, added=BOUGHT + index)
        self.observe('old_wrong', 'passed', old, country='US')
        self.observe('old_pass', 'passed', old, country='NL')
        self.observe('old_pass', 'passed', NOW - 10, target=HTTP_URL, country='US')
        self.observe('wrong_then_match', 'passed', old, country='US')
        self.observe('wrong_then_match', 'passed', NOW - 10, country='NL')
        self.observe('match_then_wrong', 'passed', old, country='NL')
        self.observe('match_then_wrong', 'passed', NOW - 10, country='US')
        self.observe('missing', 'service_error', NOW - 10, country='US')
        self.observe('conflict', 'passed', NOW - 10, country='NL')
        self.observe('conflict', 'passed', NOW - 10, target=OTHER, country='US')
        self.observe('unmeasured', 'passed', NOW - 10)
        self.observe('cutoff', 'passed', NOW - 3600, country='NL')
        report = self.build(country='NL', acceptance_summary=True, acceptance_stale_hours=1)
        self.assert_invariants(report)
        self.assertEqual(report['summary']['country_mismatch'], 4)
        checks = [item['checks']['country'] for item in report['acceptance_summary']['items']]
        self.assertEqual([x['status'] for x in checks], [
            'stale', 'stale', 'sufficient', 'order_mismatch', 'missing', 'disputed', 'missing', 'sufficient',
        ])
        self.assertEqual([x['proves_exit'] for x in checks], [False, False, True, True, False, False, False, True])
        self.assertEqual(report['acceptance_summary']['summary']['order_mismatch'], 1)
        self.assertEqual(checks[3]['reasons'], ['exit_country_mismatch'])
        self.assertIn('conflicting_same_instant', checks[5]['reasons'])
        # Plain history has counts but no per-country dates. Its last pass
        # cannot establish which country, if any, was observed recently.
        for saved in (report, self.build(country='NL')):
            args = {} if saved is report else dict(stale_after_seconds=3600)
            standalone = purchase_acceptance.evaluate(saved, **args)
            self.assertEqual(standalone['freshness']['stale_after_seconds'], 3600)
            countries = [item['checks']['country'] for item in standalone['items']]
            self.assertEqual(countries[0]['status'], 'stale')
            for index in (1, 2, 3):
                self.assertEqual(countries[index]['status'], 'disputed')
                self.assertIn('country_timing_unknown', countries[index]['reasons'])
            self.assertTrue(all(not cell['proves_exit'] for cell in countries[:-1]))
            self.assertTrue(countries[-1]['proves_exit'])
            self.assertFalse(standalone['summary']['order_mismatch'])

    def test_refund_lower_bound_at_cap_and_inconsistent_standalone_data(self):
        self.add('changed', revision=2, rotated=NOW - 30)
        self.observe('changed', 'proxy_error', NOW - 20, revision=2, traffic=500000)
        self.observe('changed', 'proxy_timeout', NOW - 10, revision=2, traffic=500000)
        report = self.build(acceptance_summary=True, traffic_limit_mb=1)
        self.assertIsNone(report['traffic']['exceeded'])
        self.assertFalse(report['acceptance_summary']['summary']['proof_of_fault'])
        self.assertEqual(report['acceptance_summary']['recheck']['blocked_reasons'], ['traffic_limit_exhausted'])
        for changes in (dict(access_failure_at=[NOW - 10, NOW + 1]), dict(verdict='working'),
                        dict(access_failures=0), dict(statuses={'service_error': 2}), dict(item=SECRET)):
            with self.assertRaisesRegex(purchase_acceptance.AcceptanceError, '^invalid_report$'):
                purchase_acceptance.evaluate(dict(report, items=[dict(report['items'][0], **changes)]))

    def test_epistemic_boundaries_entry_ip_local_sources_site_errors_and_unknown_reputation(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        primary = home / 'facts1.csv'
        secondary = home / 'facts2.csv'
        denylist = home / 'denylist.txt'
        primary.write_text(FACTS_PRIMARY, encoding='utf-8')
        secondary.write_text(FACTS_SECONDARY, encoding='utf-8')
        denylist.write_text('192.0.2.0/25\n', encoding='utf-8')

        public_conn = self.enterContext(closing(proxytool.open_db(home / 'public.sqlite3')))
        pub_ep = db.upsert_endpoint(public_conn, ENDPOINT_IPV4)
        db.add_member(public_conn, db.PUBLIC_COLLECTION_ID, pub_ep)
        public_conn.commit()

        # Item 1: entry IP is residential (disputed with mobile request, and crosscheck disputed),
        # listed in public_overlap and denylist, yet saved check passed with NL exit country.
        self.add('entry_mismatches', added=BOUGHT + 1, endpoint=self.ep_res)
        self.observe('entry_mismatches', 'passed', NOW - 30, country='NL')

        # Item 2: hostname entry IP (unknown IP / unknown network), site error only
        self.add('host_site_err', added=BOUGHT + 2, endpoint=self.ep_host)
        self.observe('host_site_err', 'service_error', NOW - 30)
        self.observe('host_site_err', 'forbidden', NOW - 20)

        # Item 3: non-listed IPv4 entry IP (must never claim clean reputation)
        self.add('not_listed_ok', added=BOUGHT + 3, endpoint=self.ep_mob)
        self.observe('not_listed_ok', 'passed', NOW - 30, country='NL')

        with patch.dict(os.environ, {
            network_facts.ENV_NAME: str(primary),
            purchase_history.CROSSCHECK_ENV: str(secondary),
        }):
            network_facts._cached.cache_clear()
            self.addCleanup(network_facts._cached.cache_clear)
            report = self.build(
                country='NL',
                network_type='mobile',
                public_overlap=True,
                blacklist_overlap=True,
                acceptance_summary=True,
                public_conn=public_conn,
                denylist_path=denylist,
            )

        self.assert_invariants(report)
        acc = report['acceptance_summary']
        item1, item2, item3 = acc['items']

        # Entry IP / local lists / site errors NEVER establish proof_of_fault or order_mismatch.
        for item in (item1, item2, item3):
            self.assertFalse(item['proof_of_fault'])
            self.assertFalse(item['order_mismatch'])
            self.assertNotEqual(item['status'], 'order_mismatch')

        self.assertEqual(item1['status'], 'disputed')
        for local_check in ('network_type', 'public_overlap', 'blacklist_overlap'):
            check = item1['checks'][local_check]
            self.assertFalse(check['proves_exit'])
            self.assertTrue(check['local_source_only'])
            self.assertFalse(check['proof_of_fault'])
            self.assertFalse(check['needs_recheck'])
            self.assertEqual(check['status'], 'disputed')
            self.assertIn('entry_ip_not_exit', check['reasons'])
            self.assertIn('local_source_only', check['reasons'])
        self.assertIn('exit_reputation_unknown', item1['checks']['blacklist_overlap']['reasons'])

        # Item 2: site errors are disputed (not fault), hostname entry is missing (not fault)
        self.assertEqual(item2['checks']['availability']['status'], 'disputed')
        self.assertEqual(item2['checks']['network_type']['status'], 'missing')
        self.assertEqual(item2['checks']['blacklist_overlap']['status'], 'missing')
        self.assertIn('entry_ip_not_literal', item2['checks']['blacklist_overlap']['reasons'])

        # Item 3: not_listed + mobile match + NL country -> sufficient; no 'clean' word anywhere
        self.assertEqual(item3['status'], 'sufficient')
        self.assertNotIn('clean', json.dumps(acc).lower())
        self.assertEqual(acc['limitations'], list(purchase_acceptance.LIMITATIONS))

        # Missing/corrupt denylist stays local/missing/disputed and never fault
        missing_deny = home / 'does-not-exist.txt'
        corrupt_deny = home / 'corrupt.txt'
        corrupt_deny.write_text('not-a-cidr-or-url\n', encoding='utf-8')
        no_data_report = self.build(
            blacklist_overlap=True, acceptance_summary=True, denylist_path=missing_deny,
        )
        self.assertEqual(
            no_data_report['acceptance_summary']['items'][0]['checks']['blacklist_overlap']['reasons'],
            ['local_denylist_missing', 'entry_ip_not_exit', 'local_source_only', 'exit_reputation_unknown'],
        )
        corrupt_report = self.build(
            blacklist_overlap=True, acceptance_summary=True, denylist_path=corrupt_deny,
        )
        self.assertEqual(
            corrupt_report['acceptance_summary']['items'][0]['checks']['blacklist_overlap']['status'],
            'disputed',
        )
        self.assertIn(
            'local_denylist_corrupt',
            corrupt_report['acceptance_summary']['items'][0]['checks']['blacklist_overlap']['reasons'],
        )

    def test_recheck_report_respects_refund_deadline_and_traffic_limit(self):
        # Empty batch -> no_items
        empty = self.build(provider='Nobody', acceptance_summary=True)
        self.assertEqual(empty['acceptance_summary']['recheck']['status'], 'no_items')
        self.assertFalse(empty['acceptance_summary']['recheck']['needed'])
        self.assertFalse(empty['acceptance_summary']['recheck']['before_refund_deadline'])

        # Sufficient batch -> not_needed
        self.add('ok', added=BOUGHT + 1)
        self.observe('ok', 'passed', NOW - 10)
        done = self.build(acceptance_summary=True, traffic_limit_mb=1)
        self.assertEqual(done['acceptance_summary']['recheck']['status'], 'not_needed')
        self.assertEqual(done['acceptance_summary']['recheck']['blocked_reasons'], [])
        self.assertEqual(done['acceptance_summary']['recheck']['traffic_limit']['state'], 'within_limit')

        # Item needing recheck (unconfirmed single failure)
        self.add('needs', added=BOUGHT + 2)
        self.observe('needs', 'proxy_timeout', NOW - 10, traffic=500_000)

        # Open deadline + within limit -> recommended
        rec = self.build(acceptance_summary=True, traffic_limit_mb=1, refund_until=NOW + 3600)
        self.assertEqual(rec['acceptance_summary']['recheck']['status'], 'recommended')
        self.assertIs(rec['acceptance_summary']['recheck']['before_refund_deadline'], True)
        self.assertEqual(rec['acceptance_summary']['recheck']['traffic_limit']['remaining_bytes'], 500_000)

        # No deadline (renewal_days only) -> needed_with_caution
        no_deadline = purchase_history.build(
            {'session': self.conn},
            dict(
                provider=PROVIDER, purchased_from=BOUGHT, purchased_until=BOUGHT + 3600,
                checks_from=BOUGHT, checks_until=NOW, renewal_days=7, acceptance_summary=True,
                traffic_limit_mb=1,
            ),
            now=NOW,
        )
        self.assertEqual(no_deadline['acceptance_summary']['recheck']['status'], 'needed_with_caution')
        self.assertEqual(no_deadline['acceptance_summary']['recheck']['caution_reasons'], ['refund_deadline_not_set'])
        self.assertIsNone(no_deadline['acceptance_summary']['recheck']['before_refund_deadline'])

        # Lower-bound traffic (rotated) -> needed_with_caution
        self.add('rot', added=BOUGHT + 3, revision=2, rotated=NOW - 100)
        self.observe('rot', 'passed', NOW - 5, revision=2)
        caution = self.build(acceptance_summary=True, traffic_limit_mb=1, refund_until=NOW + 3600)
        self.assertEqual(caution['acceptance_summary']['recheck']['status'], 'needed_with_caution')
        self.assertEqual(caution['acceptance_summary']['recheck']['caution_reasons'], ['traffic_limit_lower_bound'])
        self.assertIs(caution['acceptance_summary']['recheck']['before_refund_deadline'], True)

        # Deadline passed -> blocked
        passed = self.build(
            now=NOW + 7200, checks_until=NOW, refund_until=NOW + 3600,
            acceptance_summary=True, traffic_limit_mb=10,
        )
        self.assertEqual(passed['acceptance_summary']['recheck']['status'], 'blocked')
        self.assertIn('refund_deadline_passed', passed['acceptance_summary']['recheck']['blocked_reasons'])
        self.assertFalse(passed['acceptance_summary']['recheck']['before_refund_deadline'])

        # At exact deadline -> blocked (0 seconds left)
        at_edge = self.build(
            now=NOW, checks_until=NOW, refund_until=NOW,
            acceptance_summary=True, traffic_limit_mb=10,
        )
        self.assertEqual(at_edge['acceptance_summary']['recheck']['status'], 'blocked')
        self.assertIn('refund_deadline_reached', at_edge['acceptance_summary']['recheck']['blocked_reasons'])

        # Traffic exhausted / exceeded -> blocked
        self.conn.execute("CREATE TABLE private_traffic(id TEXT PRIMARY KEY, bytes INTEGER NOT NULL)")
        self.conn.execute("INSERT INTO private_traffic VALUES('needs', 600000)")
        exceeded = self.build(acceptance_summary=True, traffic_limit_mb=1, refund_until=NOW + 3600)
        self.assertEqual(exceeded['acceptance_summary']['recheck']['status'], 'blocked')
        self.assertIn('traffic_limit_exceeded', exceeded['acceptance_summary']['recheck']['blocked_reasons'])

        # Custom acceptance_stale_hours=1 marks a 2-hour-old working check as stale
        self.observe('ok', 'passed', NOW - 7200)
        stale_custom = self.build(
            now=NOW, checks_until=NOW - 7200, refund_until=NOW + 3600,
            acceptance_summary=True, acceptance_stale_hours=1,
        )
        # The newer observation falls outside this check window.
        self.assertEqual(stale_custom['acceptance_summary']['items'][0]['status'], 'stale')
        self.assertIn('check_window_stale', stale_custom['acceptance_summary']['items'][0]['reasons'])

    def test_personal_desk_integration_offline_read_only_and_anonymous(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        facts_file = home / 'facts.csv'
        facts_file.write_text(FACTS_PRIMARY, encoding='utf-8')
        deny_file = home / 'denylist.txt'
        deny_file.write_text('192.0.2.0/25\n', encoding='utf-8')

        # Use standard PersonalDesk.handle signature (without denylist_path kwarg, relies on home/denylist.txt)
        with closing(personal.PersonalDesk(home, system_vault_factory=secrets.MemoryVault)) as desk:
            preview = desk.handle('preview', {'text': f'http://{LOGIN}:{SECRET}@192.0.2.5:8080'})
            saved = desk.handle('import', dict(
                ticket=preview['ticket'], storage='session', provider=PROVIDER, note=NOTE,
            ))
            key = saved['items'][-1]['id']
            start = desk._db['session'].execute("SELECT created_at FROM accesses WHERE id=?", (key,)).fetchone()[0]
            history.record(desk._db['session'], key, 1, URL, 'passed', 15, start + 0.001, country='NL')
            history.record(desk._db['session'], key, 1, URL, 'proxy_error', 15, start + 0.002)
            with patch.dict(os.environ, {network_facts.ENV_NAME: str(facts_file), purchase_denylist.ENV_NAME: ''}):
                network_facts._cached.cache_clear()
                self.addCleanup(network_facts._cached.cache_clear)
                report = desk.handle(
                    'purchase-history',
                    dict(
                        provider=PROVIDER,
                        purchased_from=start - 1,
                        purchased_until=start + 1,
                        checks_from=start - 1,
                        checks_until=start + 0.003,
                        refund_until=start + 3600,
                        country='NL',
                        network_type='residential',
                        blacklist_overlap=True,
                        acceptance_summary=True,
                    ),
                )

        self.assert_invariants(report)
        rendered = json.dumps(report, allow_nan=False)
        for forbidden in (
            PROVIDER, SECRET, LOGIN, NOTE, key, str(home), '192.0.2.', 'denylist.txt',
            'facts.csv', 'service.invalid', 'http://', 'https://', 'Private-Org', '64496', 'clean',
        ):
            self.assertNotIn(forbidden, rendered)

    def test_standalone_evaluate_and_error_handling(self):
        self.add('a')
        self.observe('a', 'proxy_error', NOW - 30)
        self.observe('a', 'connect_refused', NOW - 10)
        plain = self.build()
        self.assertNotIn('acceptance_summary', plain)
        evaluated = purchase_acceptance.evaluate(plain)
        embedded = self.build(acceptance_summary=True)['acceptance_summary']
        self.assertEqual(evaluated, embedded)

        with self.assertRaisesRegex(purchase_acceptance.AcceptanceError, '^invalid_interval$'):
            purchase_acceptance.evaluate(plain, stale_after_seconds=0)
        with self.assertRaisesRegex(purchase_acceptance.AcceptanceError, '^invalid_report$'):
            purchase_acceptance.evaluate({'schema': 'wrong/1'})
        with self.assertRaisesRegex(purchase_acceptance.AcceptanceError, '^invalid_report$'):
            purchase_acceptance.evaluate(plain, item_details=[])


if __name__ == '__main__':
    unittest.main()
