"""Desktop profile filters use only retained observations in the private index."""
import json
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, history
from tests.proxies.own import test_ipv6_target169 as fixture
from tests.web import test_personal_ui as ui


NOW = 1_800_000_000
ECHO, TARGET = fixture.ECHO, fixture.TARGET
PROFILE = history.profile_id(ECHO)


class ProfileIPv6History(unittest.TestCase):
    def setUp(self):
        fixture.PrivateTargetFamily.setUp(self)
        self.clock = self.enterContext(patch.object(history.time, 'time', return_value=NOW))

    def observe(self, offset, target=ECHO, family=6, status='passed'):
        return history.record(self.conn, self.key, 1, target, status, 1, NOW + offset, family=family)

    def read(self):
        return self.desk.handle('list', {})['items'][0]['history']

    def skips(self, **fields):
        return self.desk.handle('export', dict(ids=[self.key], **fields))['skipped']

    def test_exact_profile_and_rolling_boundaries_rechecked_at_download(self):
        self.observe(-history.WEEK - 1)
        self.observe(-history.WEEK)
        self.observe(-history.DAY)
        self.observe(-1, ECHO + '/another', family=4)
        self.observe(60, status='failed')
        last = dict(profile_id=PROFILE, profile_exit_family=6)
        row = self.read()
        self.assertEqual(row['exit_family'], 4)
        site = row['sites'][1]
        self.assertIsNone(site['target_family'])
        self.assertEqual(site['ipv6'], dict(exit_24h=1, exit_7d=2, target_24h=0, target_7d=0,
                                             previous_exit_at=NOW-history.WEEK, previous_target_at=None))
        self.assertEqual(self.skips(**last, exit_family=6), 1)
        self.assertEqual(self.skips(**last, target_family=6), 1)
        self.assertEqual(self.skips(**last, ipv6_window='last_24h'), 0)
        self.assertEqual(self.skips(**last, ipv6_window='two_7d'), 0)
        self.assertEqual(self.skips(**last, ipv6_window='two_24h'), 1)
        self.clock.return_value += 1
        self.assertEqual(self.skips(**last, ipv6_window='last_24h'), 1)
        self.assertEqual(self.skips(**last, ipv6_window='two_7d'), 1)
        self.assertEqual(self.skips(**last), 0)
        self.clock.return_value += 59
        self.assertEqual(self.skips(**last), 1)

    def test_intervening_attempt_breaks_repeat_even_if_count_above_two(self):
        self.observe(-10, TARGET)
        self.observe(-8, TARGET, family=4)
        self.observe(-6, TARGET)
        fields = dict(profile_id=history.profile_id(TARGET), target_family=6, ipv6_window='two_24h')
        self.assertEqual(self.skips(**fields), 0)
        self.assertEqual(self.skips(**fields, profile_exit_family=6), 1)
        self.observe(-4, TARGET)
        self.assertEqual(self.skips(**fields, profile_exit_family=6), 0)
        self.observe(-3, TARGET, family=None)
        self.observe(-1, TARGET)
        self.assertEqual(self.skips(**fields, profile_exit_family=6), 1)
        stats = self.read()['sites'][0]['ipv6']
        self.assertEqual((stats['exit_24h'], stats['target_24h']), (4, 6))
        self.assertNotIn(fixture.HOST, json.dumps(self.read()))

    def test_unknown_http_ties_retries_and_split_retention(self):
        self.observe(-4, ECHO.replace('https:', 'http:'))
        self.assertIsNone(self.read()['exit_family'])
        self.observe(-3)
        self.observe(-3, TARGET, family=4)
        self.assertIsNone(self.read()['exit_family'])
        self.assertEqual(self.skips(profile_id=PROFILE, profile_exit_family=6), 0)
        self.assertFalse(self.observe(-3, family=4))
        self.assertEqual(self.skips(profile_id=PROFILE, profile_exit_family=6), 1)
        self.observe(-2)
        self.assertFalse(self.observe(-2, status='unknown'))
        self.assertIsNone(self.read()['exit_family'])
        self.observe(-1)
        self.conn.execute('UPDATE personal_history SET trimmed_at=?', (NOW - 1,))
        self.assertIsNone(self.read()['exit_family'])
        self.assertEqual(self.skips(profile_id=PROFILE, profile_exit_family=6), 1)

    def test_reject_ambiguous_or_unscoped_filters(self):
        self.observe(-1)
        for bad in [dict(profile_exit_family=6), dict(profile_id=PROFILE, ipv6_window='last_7d'),
                    dict(profile_id=PROFILE, profile_exit_family=6, ipv6_window='any'),
                    *(dict(profile_id=PROFILE, profile_exit_family=value) for value in (True, '6', 4, None))]:
            with self.subTest(bad=bad), self.assertRaisesRegex(personal.PersonalError, 'invalid_selection'):
                self.skips(**bad)
        with self.assertRaisesRegex(personal.PersonalError, 'check_selection_changed'):
            self.skips(profile_id=PROFILE, profile_exit_family=6, expected_accesses=[['session', 2]])

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_desktop_requires_both_observations_and_pins_export(self):
        ui.PersonalBrowserTest.run_js(self, r"""
const profile = 'd'.repeat(24), now = Date.now()/1000;
const row = (id, age, target_family) => ({...item,id,revision:1,status:'passed',checked_at:now,
  history:{exit_family:4,sites:[{profile_id:profile,origin:'https://owner.invalid',status:'passed',
    checked_at:now-5,target_family,exit_family:6,ipv6:{exit_24h:1,exit_7d:2,target_24h:0,target_7d:0,
    previous_exit_at:now-age,previous_target_at:null}}]}});
answer({...data,items:[row('a',100,null),row('b',90000,null)]});
await click('My proxies');
const choose = value => {
  const box = byTag('select').find(s => s.children.some(option => option.value === value));
  box.value = value;
  box.events.change();
};
const toggle = uiLabel('personal.profileIPv6Exit');
assert.ok(button(toggle).disabled);
choose(profile);
await click(toggle);
choose('two_7d');
assert.ok(accountBox(1));
select(accountBox(1));
choose('two_24h');
assert.ok(!accountBox(1) && !accountBox(0).checked);
assert.match(byTag('tbody')[0].textContent,/IPv6 confirmations in 24 hours/);
await click(uiLabel('personal.profileIPv6'));
assert.equal(byTag('tbody').length,0);
await click(uiLabel('personal.profileIPv6'));
select(accountBox(0));
await click('Export');
answer({content:'example',filename:'test.txt',skipped:0});
await click('Download file');
assert.equal(calls.length,2);
assert.deepEqual(calls.at(-1),['/api/personal/export',{ids:['a'],format:'txt',include_credentials:false,
  confirm:false,profile_id:profile,profile_exit_family:6,ipv6_window:'two_24h',expected_accesses:[['session',1]]}]);
""")
