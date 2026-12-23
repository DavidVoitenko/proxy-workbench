"""Private family comparison uses saved profiles and observations only."""
import json
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, history
from tests.proxies.own import test_ipv6_target169 as fixture
from tests.web import test_personal_ui as ui


NOW = 1_800_000_000
V4 = 'https://11.22.33.44:8443/private-path'
V6 = fixture.TARGET


class FamilyReport(unittest.TestCase):
    def setUp(self):
        fixture.PrivateTargetFamily.setUp(self)  # real session and offline guard
        self.enterContext(patch.object(history.time, 'time', return_value=NOW))
        self.body = dict(ids=[self.key], expected_accesses=[['session', 1]], window='24h',
                         ipv4_profile=self.save(V4), ipv6_profile=self.save(V6))

    def save(self, target, **kwargs):
        listing = self.desk.handle('profile-save', dict(storage='session', name='private-label',
                                                       target=target, **kwargs))
        return next(p['id'] for p in listing['profiles'] if p['spec']['target'] == target
                    and all(p['spec'].get(k) == v for k, v in kwargs.items()))

    def record(self, target, offset, status='passed', family=None):
        return history.record(self.conn, self.key, 1, target, status, 1, NOW + offset, family=family)

    def report(self, **fields):
        return self.desk.handle('family-report', dict(self.body, **fields))

    def test_selected_accounts_only_and_distinct_exit_family(self):
        ticket = self.desk.handle('preview', dict(text='http://private-user:private-pass@proxy.invalid:8123'))
        rows = self.desk.handle('import', dict(ticket=ticket['ticket'], storage='session'))['items']
        other, = (r['id'] for r in rows if r['id'] != self.key)
        history.record(self.conn, other, 1, V6, 'passed', 1, NOW, family=6)
        self.record(V4, -3600, family=6)
        self.record(V6, 0, family=4)
        self.record(V6 + '/other', 0, 'auth_failed')
        self.conn.execute('PRAGMA query_only=ON')
        single = self.report()
        self.assertEqual(single['counts'], dict(both_passed=1))
        report = self.report(ids=[other, self.key], expected_accesses=[['session', 1]] * 2)
        first, second = report['rows']
        self.assertEqual(first['verdict'], 'only_ipv6_checked')
        self.assertEqual((second['ipv4']['exit_family'], second['ipv6']['exit_family']), (6, 4))
        for marker in ('private-', 'proxy.invalid', '11.22', fixture.HOST, other, self.key,
                       history.profile_id(V4), history.profile_id(V6)):
            self.assertNotIn(marker, json.dumps(report))

    def test_latest_failures_unknown_and_time_boundaries(self):
        self.record(V4, -history.WEEK)
        self.record(V6, -history.DAY)
        self.record(V4, 1, 'auth_failed')
        self.assertEqual(self.report()['counts'], dict(only_ipv6_checked=1))
        self.assertEqual(self.report(window='7d')['counts'], dict(apart=1))
        self.record(V4, -9)
        self.record(V6, -8, 'blocked', family=6)
        row, = self.report()['rows']
        self.assertEqual(row['verdict'], 'ipv6_failed')
        self.assertEqual(row['ipv6']['result'], 'site_failure')
        self.assertIsNone(row['ipv6']['exit_family'])
        self.record(V4, -6, 'auth_failed')
        self.assertEqual(self.report()['counts'], dict(both_failed=1))
        self.record(V6, -5)
        self.assertEqual(self.report()['counts'], dict(ipv4_failed=1))
        self.record(V4, -4, 'network_down')
        self.assertEqual(self.report()['counts'], dict(uncertain=1))

    def test_retry_ambiguity_in_both_orders_and_split_retention(self):
        self.record(V4, -5, 'blocked')
        self.record(V6, -5)
        self.assertFalse(self.record(V4, -5))
        self.assertFalse(self.record(V6, -5, 'proxy_error'))
        row, = self.report()['rows']
        for key in ('ipv4', 'ipv6'):
            self.assertEqual(row[key]['result'], 'ambiguous')
        self.record(V4, -4)
        self.record(V6, -3)
        self.conn.execute('UPDATE personal_history SET trimmed_at=?', (NOW - 4,))
        row, = self.report()['rows']
        self.assertTrue(row['truncated'])
        self.assertEqual((row['verdict'], row['ipv4']['result']), ('uncertain', 'ambiguous'))

    def test_incomparable_or_stale_selection(self):
        self.record(V4, -10)
        for key in [self.save(V6 + '/other'), self.save(V6, expected_status=204),
                    self.save(V6.replace('https:', 'http:')), self.save(fixture.ECHO), history.profile_id(V4)]:
            with self.assertRaisesRegex(personal.PersonalError, 'invalid_family_pair'):
                self.report(ipv6_profile=key)
        with self.assertRaisesRegex(personal.PersonalError, 'invalid_selection'):
            self.report(include_credentials=True)
        self.conn.execute('UPDATE accesses SET access_revision=2')
        self.conn.execute('UPDATE personal SET revision=2')
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.report()
        self.assertEqual(self.report(expected_accesses=[['session', 2]])['counts'], dict(no_checks=1))

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_panel_download_rechecks_the_current_selection(self):
        ui.PersonalBrowserTest.run_js(self, r"""
globalThis.t = key => key;
const v4 = 'a'.repeat(24), v6 = 'b'.repeat(24);
answer({...data,profiles:[v4,v6].map(id=>({id,name:hidden,storage:'session',spec:{}}))});
await click('My proxies');
select(accountBox(1));
await click(uiLabel('family.compare'));
const selectors = byTag('select').filter(s=>s.children.some(o=>o.value===v4));
for (const [i,key] of [v4,v6].entries()) {
  selectors[i].value=key;
  selectors[i].events.change();
}
const expected=['/api/personal/family-report',{ids:['b'],expected_accesses:[['session',3]],
  ipv4_profile:v4,ipv6_profile:v6,window:'24h'}];
const passed = {result:'passed',checked_at:12345,exit_family:4};
answer({counts:{both_passed:1},rows:[{position:1,ipv4:passed,ipv6:passed,verdict:'both_passed'}]});
await click(uiLabel('family.show'));
assert.deepEqual(calls.at(-1),expected);
const missing={result:'missing',checked_at:null,exit_family:null};
answer({counts:{only_ipv4_checked:1},rows:[{position:1,ipv4:passed,ipv6:missing,verdict:'only_ipv4_checked'}]});
await click(uiLabel('family.save'));
assert.deepEqual(calls.slice(1),[expected,expected]);
const content=await downloads[0].text();
assert.ok(!content.includes(hidden) && !content.includes(address) && !content.includes(v4));
assert.equal(JSON.parse(content).rows[0].list_row,2);
assert.equal(JSON.parse(content).rows[0].verdict,'only_ipv4_checked');
""")
