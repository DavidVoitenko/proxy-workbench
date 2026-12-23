"""Saved Scrapoxy selection, real sealed files and owner routes, offline only."""
from contextlib import closing
import time
import unittest
from unittest.mock import patch

from proxy_workbench.base import file_vault
from proxy_workbench.proxies.own import check as personal_check
from tests.desktop.updates import test_scrapoxy_reimport as migration
from tests.vpn import test_vpn_country_binding134 as binding
from tests.base.test_file_vault import PHRASE
from tests.proxies.own.test_personalrotation209 import spare_port
from tests.web.test_quick_start_browser import QuickStartFixture
from tests.support.web_support import ServerFixture


def save_request(plan):
    return dict(batch=plan['batch'], slot=plan['slot'], approval=plan['approval'], confirm=True)


@unittest.skipUnless(file_vault.supported(), 'encrypted storage required')
class SavedGroup(unittest.TestCase):
    post = migration.LocalImport.post
    observe = binding.CountryBinding.observe

    def setUp(self):
        migration.LocalImport.setUp(self)
        self.desk.handle('vault-create', dict(password=PHRASE, confirm=True))

    def review(self, text=migration.FIRST, storage='file'):
        scope = dict(ticket=self.post('preview', text=text)['ticket'], storage=storage)
        scope['comparison'] = self.post('compare', **scope)['comparison']
        result = self.post('import', **scope, include_batch=True, confirm=True)
        return self.post('review-group', batch=result['batch'])

    def test_exact_membership_approval_unlock_and_stale_file(self):
        self.post('open-group', 409)
        file_plan = self.review()
        session = self.review(storage='session')
        request = save_request(dict(session, slot=file_plan['slot']))
        self.post('save-group', 409, **request)
        scope = dict(ticket=self.post('preview', text=migration.FIRST.splitlines()[1])['ticket'], storage='file')
        plan = self.post('review-group', **scope, comparison=self.post('compare', **scope)['comparison'])
        request = save_request(plan)
        self.post('save-group', 400, **request, lines=[1])
        for change in (dict(approval='stale'), dict(confirm=1), dict(slot='wrong')):
            self.post('save-group', 409, **dict(request, **change))
        self.post('save-group', **request)
        self.post('save-group', 409, **request)
        opened = self.post('open-group')
        self.assertEqual(opened['lines'], [1])
        self.assertNotEqual(opened['batch'], plan['batch'])
        self.assertIsNone(self.desk.ticket)
        self.assertIsNone(self.desk.worker)
        self.assertIsNone(self.desk.listener)
        self.assertEqual([r[1] for r in self.desk._db['file'].execute('PRAGMA table_info(scrapoxy_group)')],
                         ['line', 'id', 'revision'])
        self.desk.handle('vault-lock', {})
        self.post('open-group', 409)
        self.desk.handle('vault-unlock', dict(password=PHRASE))
        self.post('forget-group', 409, slot=opened['slot'], confirm=True)
        self.post('review-group', 409, batch=opened['batch'])
        current = self.post('open-group')
        path = self.home / file_vault.FILENAME
        raw = path.read_bytes()
        for marker in migration.PRIVATE:
            self.assertNotIn(marker.encode(), raw)
        path.write_bytes(raw + b'!')
        self.assertEqual(self.post('open-group', 409)['code'], 'vault_changed')
        self.post('review-group', 409, batch=current['batch'])
        self.assertEqual(path.read_bytes(), raw + b'!')

    def test_fresh_corroborated_country_and_stale_revision_or_deletion(self):
        plan = self.review()
        self.now = time.time()
        one, two, no_auth = self.desk.listing()['items']
        self.observe(one, age=1000)
        self.observe(two, evidence=('conflict', 'DE', 'NL'))
        self.observe(no_auth)
        self.post('save-group', **save_request(plan))
        self.assertEqual(self.post('open-group')['exits'], [])
        self.observe(one, age=3)
        check = self.post('open-group')
        choice, = check['exits']
        self.assertEqual((choice['line'], choice['country']), (1, 'DE'))
        self.observe(one, code='GB', age=1)
        self.post('start-group-port', 409, **choice, batch=check['batch'], port=spare_port(), confirm=True)
        self.desk.handle('rotate', dict(ids=[two['id']], password='replacement-test-credential'))
        self.post('check-group', 409, batch=check['batch'], approval=check['approval'], confirm=True,
                  target='https://owner.example.org/ip')
        self.assertTrue(self.post('open-group')['changed'])
        self.desk.handle('delete', dict(ids=[one['id']]))
        stale = self.post('open-group')
        self.assertEqual(stale, dict(changed=True, lines=[1, 2, 3], slot=check['slot']))
        self.post('forget-group', 409, slot=stale['slot'], confirm=1)
        self.post('forget-group', slot=stale['slot'], confirm=True)
        self.post('open-group', 409)
        self.assertEqual(self.desk.listing()['summary']['total'], 2)
        self.assertIsNone(self.desk.listener)
        self.assertIsNone(self.desk.worker)

    def test_failed_replace_preserves_previous_group(self):
        self.post('save-group', **save_request(self.review()))
        next_plan = self.review('http://new.invalid:8080')
        with patch.object(self.desk._file, 'save', side_effect=OSError):
            self.assertEqual(self.post('save-group', 409, **save_request(next_plan))['code'], 'vault_write')
        self.assertIsNone(self.desk._file)
        self.desk.handle('vault-unlock', dict(password=PHRASE))
        self.assertEqual(self.post('open-group')['lines'], [1, 2, 3])


@unittest.skipUnless(file_vault.supported(), 'encrypted storage required')
class DesktopSavedGroup(QuickStartFixture):
    def test_restart_review_without_export_check_and_forget(self):
        from playwright.sync_api import expect

        self.app.personal.handle('vault-create', dict(password=PHRASE, confirm=True))
        self.app.personal.handle('profile-save', dict(name='Exit', storage='file',
                                                      target='https://owner.example.org/ip', exit_lookup=True))
        measurement = personal_check._Measurement(('passed', 10, 'DE', 'passed', 0, 4))
        measurement.country_evidence = ('confirmed', 'DE', 'DE')
        checks = self.enterContext(patch.object(personal_check, 'check_one', return_value=measurement))
        card = self.page.locator('#scrapoxy-import')

        def click(label, confirm=False):
            if confirm:
                self.page.once('dialog', lambda d: d.accept())
            card.get_by_role('button', name=label).click()

        def panel():
            self.open()
            self.page.locator('button[data-tab="sources"]').click()
            click('Import my exported list')

        panel()
        card.locator('input[type=file]').set_input_files(
            dict(name='fixture.txt', mimeType='text/plain', buffer=b'\nhttp://owner:example@edge.invalid:8080'))
        click('Review records')
        card.locator('select').first.select_option('file')
        card.get_by_role('checkbox').check()
        click('Import to My proxies', True)
        click('Review all matching accounts')
        click('Save group in encrypted file', True)
        expect(card).to_contain_text('Group saved.')
        self.page.goto('about:blank')
        self.server.close()
        server = self.enterContext(closing(ServerFixture(self.home)))
        self.app = server.app
        self.base = f'http://127.0.0.1:{server.server.server_port}/'
        self.app.personal._factory = lambda: None
        self.app.personal.schedule.background = False
        self.app.personal.handle('vault-unlock', dict(password=PHRASE))
        panel()
        click('Open saved Scrapoxy group')
        expect(card).to_contain_text('Line 2')
        expect(card.locator('input[type=file]')).to_have_value('')
        self.assertIsNone(self.app.personal.ticket)
        checks.assert_not_called()
        card.get_by_label('Saved check profile').select_option(index=1)
        click('Check all matching accounts', True)
        expect(card.get_by_label('Fixed local port')).to_be_visible()
        expect(card).to_contain_text('Line 2 · DE')
        self.assertEqual(checks.call_count, 1)
        click('Forget saved group', True)
        expect(card).to_contain_text('Saved selection removed.')
        click('Open saved Scrapoxy group')
        expect(card).to_contain_text('No group saved.')
        self.assertEqual(self.app.personal.listing()['summary']['passed'], 1)
