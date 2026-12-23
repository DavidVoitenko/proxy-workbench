"""Desktop application rules, with a session-only synthetic exit and loopback Chrome."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.desktop.updates import version_notice
from proxy_workbench.vpn.clients import app_routes as vpn_app_routes
from proxy_workbench.vpn.exits import Source, parse_exit
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as fixture


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class ApplicationProfileBrowser(unittest.TestCase):
    def test_preset_exceptions_consent_and_downloaded_rules(self):
        from playwright.sync_api import expect

        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        browser.PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        selection = fixture.DesktopPreview.grant(self, scheme='https')
        exit_ = parse_exit(f'https://{fixture.USER}:{fixture.SECRET}@{fixture.HOST}:8080',
                           source=Source.OWNER_APPROVED)
        panel = self.page.locator('#vpn-preview')
        button = browser.PersonalBrowser.button
        button(panel, 'VPN setup').click()
        panel.get_by_role('checkbox', name='QA').check()
        panel.get_by_label('Device profile format').select_option(label='Clash YAML')
        panel.locator('summary').filter(has_text='Allowed applications').click()
        apps = panel.get_by_label('Allowed applications', exact=True)
        direct = panel.get_by_role('textbox', name='Direct TCP without the exit', exact=True)
        blocked = panel.get_by_role('textbox', name='Blocked applications', exact=True)
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        passwords = panel.get_by_role('checkbox', name='Include passwords', exact=True)
        save = button(panel, 'Save application profile')
        preview = panel.locator('#vpn-app-preview')

        # The last line must be rejected, not silently discarded at a textarea length limit.
        too_many = '\n'.join(f'{i:03d}' + 'a' * 125 for i in range(65))
        apps.fill(too_many)
        expect(apps).to_have_value(too_many)
        trust.check()
        expect(save).to_be_disabled()
        expect(preview).to_contain_text('64 distinct executable names')
        apps.fill('firefox.exe\nExample App')
        expect(trust).not_to_be_checked()
        blocked.fill('Updater.exe')
        trust.check()
        passwords.check()
        trust.uncheck()
        expect(passwords).not_to_be_checked()

        games = ['steam.exe', 'cs2.exe', 'dota2.exe', 'Discord.exe']
        preset = panel.get_by_label('Optional set of process names')
        target = panel.get_by_label('Where to add these names')
        add = button(panel, 'Add names to the list')
        trust.check()
        passwords.check()
        preset.select_option(label='Games and Discord on Windows')
        target.select_option(label='Direct TCP without the exit')
        expect(direct).to_have_value('')
        add.click()
        expect(direct).to_have_value('\n'.join(games))
        expect(trust).not_to_be_checked()
        expect(passwords).not_to_be_checked()
        expect(preview).to_contain_text(', '.join(games))
        expect(preview).to_contain_text('Direct connections bypass your exit')
        preset.select_option(label='Games and Discord on Windows')
        target.select_option(label='Blocked applications')
        add.click()
        expect(blocked).to_have_value('Updater.exe')
        blocked.fill('Updater.exe\nSTEAM.EXE')
        trust.check()
        expect(save).to_be_disabled()
        expect(preview).to_contain_text('duplicates')
        blocked.fill('Updater.exe\nTracker.exe')
        expect(trust).not_to_be_checked()

        dialogs, requests, downloads = [], [], []

        def prompt(dialog):
            dialogs.append(dialog.message)
            if len(dialogs) == cancel_at:
                dialog.dismiss()
            else:
                dialog.accept()

        self.page.on('dialog', prompt)
        self.page.on('download', lambda download: downloads.append(download))
        def capture(req):
            if req.url.endswith(fixture.URL):
                body = req.post_data_json
                # A periodic status poll can land while a consent dialog is open.
                # Still reject any other request, including a poll with extra fields.
                if body != {'action': 'wake-status'}:
                    requests.append(body)

        self.page.on('request', capture)
        for cancel_at in (1, 2, 3):
            dialogs.clear()
            trust.check()
            passwords.check()
            expect(button(panel, 'Save device profile')).to_be_disabled()
            expect(button(panel, 'Create local subscription')).to_be_disabled()
            save.click()
            self.assertEqual(len(dialogs), cancel_at)
            expect(trust).not_to_be_checked()
            expect(passwords).not_to_be_checked()
            expect(save).to_be_disabled()
            self.assertFalse(requests or downloads)
        self.assertIn('blocks all UDP', dialogs[0])
        self.assertIn('\n'.join(games), dialogs[1])
        self.assertIn('readable logins and passwords', dialogs[2])

        cancel_at = None
        dialogs.clear()
        trust.check()
        with self.page.expect_download() as downloaded:
            save.click()
        self.assertEqual(len(dialogs), 2)
        self.assertIn('Allow direct TCP connections', dialogs[1])
        expect(trust).not_to_be_checked()
        expect(passwords).not_to_be_checked()
        expect(save).to_be_disabled()
        self.assertEqual(len(downloads), 1)
        body, = requests
        self.assertEqual(body['action'], 'app-export')
        self.assertEqual(body['selection'], selection)
        self.assertTrue(body['confirm_direct'])
        self.assertFalse(body['include_credentials'] or body['confirm_credentials'])
        self.assertEqual(downloaded.value.suggested_filename, 'workbench-apps.yaml')
        raw = downloaded.value.path().read_bytes()
        doc = json.loads(raw)
        tag = 'exit-' + exit_.id
        self.assertEqual(doc['rules'], [
            'NETWORK,UDP,REJECT', 'PROCESS-NAME,Updater.exe,REJECT', 'PROCESS-NAME,Tracker.exe,REJECT',
            'PROCESS-NAME,firefox.exe,' + tag, 'PROCESS-NAME,Example App,' + tag,
            *(f'PROCESS-NAME,{name},DIRECT' for name in games), 'MATCH,REJECT'])
        self.assertEqual(doc['proxies'], [dict(name=tag, server=fixture.HOST, port=8080, type='http',
                                              tls=True, **{'skip-cert-verify': False})])
        self.assertTrue(vpn_app_routes.verify(raw, [exit_], ['firefox.exe', 'Example App'],
                                              direct_apps=games, blocked_apps=['Updater.exe', 'Tracker.exe'],
                                              confirm_direct=True))
        state = self.server.client.post(fixture.URL, json={'action': 'status'}).json()
        self.assertFalse(state['running'] or state['tunnel'] or state['devices']['listening'])
