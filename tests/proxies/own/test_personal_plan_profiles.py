"""Local manual recovery through the private desk and its shipped form."""
import asyncio
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network.corporate import personal_ca as corporate_personal_ca
from proxy_workbench.base import file_vault, secrets
from proxy_workbench.proxies.own import desk as personal, check as personal_check
from proxy_workbench.sites import reference_store
from tests.proxies.checks import test_personal_browser as browser
from tests.support.offline_guard import offline_network
from tests.proxies.own.test_loss247 import PASSWORD, add


SITE = 'https://owner.invalid/private-path'
SPEC = dict(target=SITE, expected_status=201, contains='private-rule', interval_min=37)
PASSED = 'passed', 1, None, 'passed', 0, None


def interrupt(desk, spec, storage='system', *, retry=False):
    ids = add(desk, storage=storage, ports=[8100, 8101])
    with patch.object(personal_check, 'check_one', side_effect=[PASSED, asyncio.CancelledError()]):
        desk.handle('check', dict(spec, ids=ids, keep_remaining=True, retry_quarantined=retry),
                    launch_limits=dict(workers=1, rate=10))
        desk.worker.join(5)
    plan, = desk.handle('list', {})['saved_checks']
    return plan


def matches(desk):
    view = desk.handle('list', {})
    plan, = view['saved_checks']
    return [view['profiles'][index]['name'] for index in plan.get('matching_profiles', [])]


class ExactManualProfile(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.desk = personal.PersonalDesk(home, system_vault_factory=secrets.MemoryVault)
        self.addCleanup(self.desk.close)

    def save(self, spec, name='Candidate'):
        self.desk.handle('profile-save', dict(spec, storage='session', name=name))

    def test_only_effective_manual_settings_match_and_consent_is_still_required(self):
        plan = interrupt(self.desk, SPEC, retry=True)
        for override in [dict(interval_min=38), dict(exit_lookup=True), dict(contains='different'),
                         dict(expected_status=200), dict(target=SITE + '-other')]:
            self.save(dict(SPEC, **override))
            self.assertEqual(matches(self.desk), [])
        self.save(SPEC, 'Exact')
        self.assertEqual(matches(self.desk), ['Exact'])
        latest, = self.desk.handle('list', {})['saved_checks']
        self.assertEqual(len(latest.pop('matching_profiles')), 1)
        self.assertEqual(latest, plan)
        for consent in [dict(confirm=True), dict(retry_quarantined=True)]:
            with self.assertRaisesRegex(personal.PersonalError, 'invalid_request'):
                self.desk.handle('check-resume', dict(SPEC, token=plan['token'], **consent))
        self.assertEqual(matches(self.desk), ['Exact'])

    def test_current_ca_is_used_for_both_suggestion_and_resume(self):
        self.save(SPEC)
        with patch.object(corporate_personal_ca, 'binding_for', return_value=SimpleNamespace(identity='a' * 64)) as ca:
            plan = interrupt(self.desk, SPEC)
            self.assertEqual(matches(self.desk), ['Candidate'])
            ca.return_value = SimpleNamespace(identity='b' * 64)
            self.assertEqual(matches(self.desk), [])
            with self.assertRaisesRegex(personal.PersonalError, 'check_profile_changed'):
                self.desk.handle('check-resume', dict(SPEC, token=plan['token'], confirm=True))
            ca.side_effect = ValueError('unavailable')
            self.assertEqual(matches(self.desk), [])
        self.assertEqual(matches(self.desk), [])

    def test_saved_reference_can_change_while_explicit_copy_still_matches(self):
        spec = dict(target=SITE)
        self.save(spec, 'Automatic')
        original = dict(sha256='a' * 64, bytes=20)
        self.save(dict(spec, reference=original), 'Pinned')
        with patch.object(reference_store, 'lookup', return_value=original) as lookup:
            interrupt(self.desk, spec)
            self.assertEqual(matches(self.desk), ['Automatic', 'Pinned'])
            lookup.return_value = dict(original, bytes=21)
            self.assertEqual(matches(self.desk), ['Pinned'])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
@unittest.skipUnless(file_vault.supported(), 'requires an encrypted SQLite vault')
class DesktopRestore(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)

    def setUp(self):
        # Seed the durable queue before any Desktop panel opens its desk.
        server = browser.web_support.ServerFixture

        def restart(home):
            desk = personal.PersonalDesk(home, system_vault_factory=secrets.MemoryVault)
            try:
                desk.handle('vault-create', dict(password=PASSWORD, confirm=True))
                desk.handle('profile-save', dict(SPEC, storage='file', name='Saved copy'))
                desk.handle('profile-save', dict(SPEC, storage='file', name='Other rule', expected_status=204))
                self.assertEqual(interrupt(desk, SPEC)['pending'], 1)
            finally:
                desk.close()
            return server(home)

        with patch.object(browser.web_support, 'ServerFixture', restart):
            browser.PersonalBrowser.setUp(self)
        self.panel = self.page.locator('#personal-proxies')
        self.box = self.panel.locator('.maint-block').filter(has_text='Continue saved check')
        self.target = self.panel.get_by_label('Site to check', exact=True)
        self.desk = self.server.app.personal
        self.desk._factory = secrets.MemoryVault
        self.desk.handle('vault-unlock', dict(password=PASSWORD))
        self.check = self.enterContext(patch.object(personal_check, 'check_one', return_value=PASSED))

    def test_multiple_candidates_fill_only_on_choice_then_continue_only_pending(self):
        from playwright.sync_api import expect
        self.desk.handle('profile-save', dict(SPEC, storage='session', name='Session copy'))
        self.button(self.panel, 'My proxies').click()
        expect(self.box).to_contain_text('1 of 2 checks still pending')
        expect(self.button(self.box, 'Load profile')).to_have_count(2)
        expect(self.box).not_to_contain_text('Other rule')
        expect(self.target).to_have_value('')
        self.target.fill('https://unrelated.invalid/')
        self.button(self.box.locator('.button-row').filter(has_text='Saved copy'), 'Load profile').click()
        expect(self.target).to_have_value(SITE)
        expect(self.panel.get_by_label('Profile name', exact=True)).to_have_value('Saved copy')
        expect(self.panel.get_by_label('Optional response text')).to_have_value(SPEC['contains'])
        expect(self.panel.get_by_label('Accepted HTTP code')).to_have_value('201')
        expect(self.panel.get_by_label('Minimum interval per address')).to_have_value('37')
        self.page.once('dialog', lambda d: d.dismiss())
        self.button(self.box, 'Continue saved check').click()
        self.check.assert_not_called()
        self.assertIsNone(self.desk.worker)
        self.page.once('dialog', lambda d: d.accept())
        self.button(self.box, 'Continue saved check').click()
        expect(self.box).to_have_count(0)
        self.check.assert_awaited_once()
        self.assertEqual(self.check.await_args.args[2].port, 8101)
        self.assertEqual(self.desk.handle('list', {})['saved_checks'], [])

    def test_lock_between_listing_and_click_does_not_restore_the_hidden_profile(self):
        from playwright.sync_api import expect
        self.button(self.panel, 'My proxies').click()
        load = self.button(self.box, 'Load profile')
        expect(load).to_have_count(1)
        self.desk.handle('vault-lock', {})
        load.click()
        expect(load).to_have_count(0)
        expect(self.box).to_be_visible()
        expect(self.target).to_have_value('')
        expect(self.panel).not_to_contain_text('Saved copy')
        self.check.assert_not_called()
