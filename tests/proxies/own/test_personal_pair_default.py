"""Private Desktop pair defaults. No service requests outside the fake transport."""
import os
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.own import desk as personal, check as personal_check
from tests.proxies.own import test_paired_checks149 as paired
from tests.proxies.own.test_paired_checks149 import ALTERED, ORIGIN, PAGES, PAIR, SERVICE, TEXT, JS, response


class PairDefault(unittest.TestCase):
    setUp = paired.PairedChecks.setUp
    install = paired.PairedChecks.install
    client = paired.PairedChecks.client
    save = paired.PairedChecks.save
    check = paired.PairedChecks.check
    finish = paired.PairedChecks.finish
    assert_pair = paired.PairedChecks.assert_pair

    def choose(self, entry, **fields):
        body = dict(action='save', storage=entry['storage'], id=entry['id'], confirm=True)
        profiles = self.desk.handle('pair-default', dict(body, **fields))['profiles']
        return next(p for p in profiles if p['id'] == entry['id'] and p['storage'] == entry['storage'])

    def test_explicit_scope_fingerprints_and_revocation(self):
        profile = self.save()
        with self.assertRaisesRegex(personal.PersonalError, 'confirmation_required'):
            self.choose(profile, confirm=1)
        approved = self.choose(profile)
        self.assertTrue(approved['pair_active'])
        request = dict(profile['spec']['reference_pair'], default_token=approved['pair_default'])
        for target in ('http://owned.invalid', ORIGIN + ':8443', 'https://other.invalid',
                       ORIGIN + '/?x', ORIGIN + '/foo/../health'):
            with self.subTest(target=target), self.assertRaises(personal.PersonalError):
                self.check(target=target, reference_pair=request)
        for override in (dict(default_token='bad'), dict(text=ORIGIN + '/other.txt'),
                         dict(confirm_owner='other.invalid'), dict(references={})):
            with self.assertRaises(personal.PersonalError):
                self.check(reference_pair=dict(request, **override))
        self.install('js', ALTERED)
        self.assertFalse(self.desk.listing()['profiles'][0]['pair_active'])
        with self.assertRaisesRegex(personal.PersonalError, 'pair_changed'):
            self.check(reference_pair=request)
        with self.assertRaisesRegex(personal.PersonalError, 'pair_changed'):
            self.save(reference_pair=request)
        self.assertEqual(self.choose(profile, action='remove', token=approved['pair_default']), profile)
        with self.assertRaisesRegex(personal.PersonalError, 'pair_changed'):
            self.choose(profile)
        self.install('js', JS)
        again = self.choose(profile)
        self.assertNotEqual(again['pair_default'], approved['pair_default'])
        with self.assertRaisesRegex(personal.PersonalError, 'pair_changed'):
            self.check(reference_pair=request)
        self.resolve.assert_not_called()
        self.assertFalse(self.requests)

    def test_no_invisible_requests_or_schedule_changes(self):
        profile = self.save()
        scheduled = self.desk.handle('schedule', dict(action='create', confirm=True, storage='session',
                                                      ids=self.ids, profile_id=profile['id'], interval_min=15))
        approved = self.choose(profile)
        self.assertEqual(self.desk.handle('schedule', dict(action='list'))['plans'], scheduled['plans'])
        self.desk.handle('check', dict(ids=self.ids, target=SERVICE))
        self.finish()
        self.assertEqual([url for _, url, _ in self.requests], [SERVICE])
        request = dict(profile['spec']['reference_pair'], default_token=approved['pair_default'])
        saved = self.save(name='Next', target=PAIR['text'], reference_pair=request)
        self.assertEqual(saved['spec']['reference_pair'], profile['spec']['reference_pair'])
        item = self.check(target=ORIGIN + ':443/control.txt', reference_pair=request)
        self.assert_pair(item, 'matched', 'matched', 'matched')
        self.assertEqual([url for _, url, _ in self.requests], [SERVICE, PAIR['text'], PAIR['js']])
        self.assertEqual(item['history']['sites'][0]['profile_id'], saved['id'])
        self.choose(profile, action='remove', token=approved['pair_default'])
        self.install('js', ALTERED)
        self.now += 901
        self.assertTrue(self.desk.schedule.action(dict(action='run-due'))['started'])
        self.assert_pair(self.finish(), 'matched', 'matched', 'matched')

    def test_encrypted_profile_conflict_lock_and_delete(self):
        password = 'fixture-only-42-not-real'
        self.desk.handle('vault-create', dict(password=password, confirm=True))
        profile = self.save(storage='file')
        approved = self.choose(profile)
        self.desk.handle('vault-lock', {})
        self.assertFalse(self.desk.listing()['profiles'])
        with self.assertRaisesRegex(personal.PersonalError, 'pair_changed'):
            self.check(reference_pair=dict(profile['spec']['reference_pair'], default_token=approved['pair_default']))
        session = self.choose(self.save())
        self.desk.handle('vault-unlock', dict(password=password))
        self.assertEqual([p['pair_active'] for p in self.desk.listing()['profiles']], [False, False])
        self.choose(session, action='remove', token=session['pair_default'])
        self.assertEqual(self.desk.listing()['profiles'][-1], approved)
        self.desk.handle('profile-delete', dict(storage='file', id=profile['id'], confirm=True))
        self.assertNotIn('pair_default', self.save(storage='file', name='Recreated'))
        self.assertFalse(self.requests)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class PairDefaultBrowser(unittest.TestCase):
    def test_confirm_new_check_skip_and_reset(self):
        from playwright.sync_api import expect
        from tests.proxies.checks.test_personal_browser import PersonalBrowser
        PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        ticket = self.desk.handle('preview', dict(text='http://proxy.invalid:8041'))['ticket']
        self.desk.handle('import', dict(ticket=ticket, storage='session'))
        paired.PairedChecks.install(self, 'text', TEXT)
        paired.PairedChecks.install(self, 'js', JS)
        paired.PairedChecks.save(self)
        self.requests = []
        self.reply = lambda path: response(PAGES[path])
        self.enterContext(patch.object(personal_check, 'resolve_address', return_value='127.0.0.1'))
        self.enterContext(patch.object(personal_check, 'private_client',
                                       side_effect=lambda *args: paired.PairedChecks.client(self, *args)))
        area = self.page.locator('#personal-proxies')
        button = PersonalBrowser.button
        profiles = area.get_by_text('Checks and profiles', exact=True)
        button(area, 'My proxies').click()
        profiles.click()
        approve = button(area, 'Use pair by default')
        self.page.once('dialog', lambda d: d.dismiss())
        approve.click()
        self.assertNotIn('pair_default', self.desk.listing()['profiles'][0])
        prompts = []
        self.page.on('dialog', lambda d: (prompts.append(d.message), d.accept()))
        approve.click()
        expect(area).to_contain_text('Use pair by default ✓')
        for value in (ORIGIN, PAIR['text'], PAIR['js'], 'two extra GETs', 'SHA-256'):
            self.assertIn(value, prompts[0])
        button(area, 'My proxies').click()
        target = area.get_by_label('Site to check', exact=True)
        use = area.get_by_label('Check my saved text and JavaScript files')
        target.fill(SERVICE)
        expect(use).to_be_checked()
        expect(area.get_by_text(PAIR['text'], exact=True)).to_be_visible()
        expect(area.get_by_text(PAIR['js'], exact=True)).to_be_visible()
        profiles.click()
        code = area.get_by_label('Accepted HTTP code')
        code.fill('204')
        expect(use).not_to_be_checked()
        code.fill('200')
        expect(use).to_be_checked()
        profiles.click()
        for other in (ORIGIN + ':8443/health', 'http://owned.invalid/health', 'https://other.invalid/', SERVICE + '?x'):
            target.fill(other)
            expect(use).not_to_be_checked()
        target.fill(ORIGIN + ':443/health')
        expect(use).to_be_checked()
        self.assertFalse(self.requests)
        button(area, 'Check all now').click()
        expect(area).to_contain_text('.js · Matches reference')
        self.assertEqual([url for _, url, _ in self.requests], [SERVICE, PAIR['text'], PAIR['js']])
        use.uncheck()
        # The button can still be enabled while the async POST is in flight.
        # Observe this exact dispatch before waiting for its completion.
        with self.page.expect_response('**/api/personal/check') as second:
            button(area, 'Check all now').click()
        self.assertEqual(second.value.status, 200)
        self.desk.worker.join(5)
        self.assertFalse(self.desk.running)
        expect(button(area, 'Check all now')).to_be_enabled()
        self.assertEqual([url for _, url, _ in self.requests], [SERVICE, PAIR['text'], PAIR['js'], SERVICE])
        profiles.click()
        button(area, 'Reset default pair').click()
        expect(area).to_contain_text('Reset default pair ✓')
        button(area, 'My proxies').click()
        target.fill(SERVICE)
        expect(use).not_to_be_checked()
        profiles.click()
        button(area, 'Load profile').click()
        expect(use).to_be_checked()
