"""Fresh, per-revision exit observations for one manually approved personal pool."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import history as personal_history
from proxy_workbench.vpn import personal as vpn_personal
from tests.vpn import test_vpn_personal as fixture


class CountryBinding(unittest.TestCase):
    setUp = fixture.PoolTests.setUp
    add = fixture.PoolTests.add
    error = fixture.PoolTests.error

    def observe(self, item, code='DE', *, age=10, evidence='confirmed', target=fixture.TARGET, family=4,
                update=True, status='passed'):
        conn = self.desk._db[item['storage']]
        at = self.now - age
        proof = ('confirmed', code, code) if evidence == 'confirmed' else evidence
        self.assertTrue(personal_history.record(conn, item['id'], item['revision'], target, status, 15, at,
                                                country=code, country_evidence=proof, family=family))
        if update:
            conn.execute('UPDATE personal SET checked_at=?,status=?,country=?,latency_ms=15 WHERE id=?',
                         (at, status, code, item['id']))

    def test_exact_approval_order_and_no_private_details(self):
        items = self.add(fixture.TEXT + '\nsocks5://other:private@other.invalid:8000')
        self.observe(items[0])
        self.observe(items[1], 'NL', family=6)
        self.error('approval_required', self.pool.resolve_countries)
        with patch.object(self.desk._session, 'get', side_effect=AssertionError('unexpected credential read')):
            seen = self.pool.candidates()
            self.assertEqual([x['verified_country'] for x in seen], ['DE', 'NL'])
            self.pool.approve(fixture.selection(seen[::-1]), confirm=True)
        for marker in ('private-', 'invalid', 'sec_', 'profile_id', 'origin'):
            self.assertNotIn(marker, json.dumps(seen))
        seen[0]['verified_country'] = 'US'
        exits, codes = self.pool.resolve_countries()
        self.assertEqual(codes, ['NL', 'DE'])
        self.assertEqual([e.id for e in exits], [e.id for e in self.pool.resolve()])
        codes.clear()
        self.assertEqual(self.pool.resolve_countries()[1], ['NL', 'DE'])

    def test_unconfirmed_provider_or_old_observation_never_fills_a_gap(self):
        items = self.add('\n'.join(f'node-{i}.invalid:8000' for i in range(8)), provider='DE')
        self.observe(items[0], evidence=None)
        self.observe(items[1], evidence=('single', 'DE', None))
        self.observe(items[2], evidence=('conflict', 'DE', 'NL'))
        self.observe(items[3], target='http://service.invalid/ready')
        self.observe(items[4], family=None)
        self.observe(items[5])
        self.observe(items[5], 'NL', age=2, update=False)
        self.observe(items[6])
        self.observe(items[6], target='https://other.invalid/')
        self.observe(items[7])
        self.observe(items[7], age=2, evidence=None, family=None)
        seen = self.pool.candidates()
        self.assertEqual(len(seen), 8)
        for row in seen:
            self.assertNotIn('verified_country', row)
            self.pool.approve(fixture.selection([row]), confirm=True)
            self.error('country_unverified', self.pool.resolve_countries)
            self.assertEqual(len(self.pool.resolve()), 1)

    def test_no_vault_read_until_every_country_has_been_verified(self):
        items = self.add(fixture.TEXT + '\nhttp://u:p@other.invalid:8000')
        self.observe(items[0])
        self.observe(items[1], evidence=None)
        self.pool.approve(fixture.selection(items), confirm=True)
        with patch.object(self.desk._session, 'get', side_effect=AssertionError('premature secret read')) as read:
            self.error('country_unverified', self.pool.resolve_countries)
            read.assert_not_called()

    def test_helper_checks_current_timestamp_revision_and_country(self):
        item, = self.add()
        self.observe(item)
        live, = self.desk.handle('list', {})['items']
        self.assertEqual(vpn_personal.observed_country(live, now=self.now), 'DE')
        for change in (dict(country='NL'), dict(country=None, provider_country='DE'),
                       dict(revision=2), dict(checked_at=self.now - 11), dict(status='failed')):
            self.assertIsNone(vpn_personal.observed_country(dict(live, **change), now=self.now))
        altered = deepcopy(live)
        altered['history']['sites'][0]['origin'] = 'http://site.invalid'
        self.assertIsNone(vpn_personal.observed_country(altered, now=self.now))
        self.assertIsNone(vpn_personal.observed_country(live, now=self.now + vpn_personal.MAX_AGE))

    def test_renewed_timestamp_or_different_country_during_prompt_rejected(self):
        item, = self.add()
        self.observe(item)
        self.pool.approve(fixture.selection([item]), confirm=True)
        read = self.desk._session.get
        for age, code in ((7, 'DE'), (4, 'NL')):
            def update(ref):
                self.observe(item, code, age=age)
                return read(ref)

            with patch.object(self.desk._session, 'get', side_effect=update):
                self.error('country_unverified', self.pool.resolve_countries)
            self.assertEqual(self.pool.resolve_countries()[1], [code])

    def test_revocation_and_expiry_during_prompt_leave_no_selection(self):
        item, = self.add()
        self.observe(item)
        read = self.desk._session.get
        for operation in (self.pool.revoke, lambda: setattr(self, 'now', self.now + vpn_personal.MAX_AGE)):
            self.pool.approve(fixture.selection([item]), confirm=True)

            def invalidate(ref):
                operation()
                return read(ref)

            with patch.object(self.desk._session, 'get', side_effect=invalidate):
                self.error('approval_expired', self.pool.resolve_countries)
            self.error('approval_required', self.pool.resolve_countries)

    def test_full_selection_with_multiple_accounts_on_same_host(self):
        items = self.add('\n'.join(f'http://user{i}:pass@same.invalid:8000' for i in range(30)))
        expected = ['DE' if i % 2 else 'NL' for i in range(30)]
        for item, code in zip(items, expected, strict=True):
            self.observe(item, code)
        self.pool.approve(fixture.selection(items[::-1]), confirm=True)
        exits, codes = self.pool.resolve_countries()
        self.assertEqual(len({entry.id for entry in exits}), 30)
        self.assertEqual(codes, expected[::-1])
