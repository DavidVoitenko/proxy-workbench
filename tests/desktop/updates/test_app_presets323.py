"""Use the Desktop application editor without launching the named programs."""
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.desktop.updates import version_notice
from tests.proxies.checks import test_personal_browser as browser
from tests.vpn import test_vpn_preview as fixture


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Chrome')
class Presets(unittest.TestCase):
    def test_explicit_download_of_reviewed_names(self):
        from playwright.sync_api import expect

        self.enterContext(patch.object(version_notice.VersionNotice, 'start'))
        browser.PersonalBrowser.setUp(self)
        self.desk = self.server.app.personal
        fixture.DesktopPreview.grant(self, scheme='https')
        panel = self.page.locator('#vpn-preview')
        button = browser.PersonalBrowser.button
        button(panel, 'VPN setup').click()
        panel.get_by_role('checkbox', name='QA').check()
        panel.get_by_label('Device profile format').select_option(label='Clash YAML')
        panel.locator('summary').filter(has_text='Allowed applications').click()
        panel.get_by_label('Allowed applications', exact=True).fill('browser')
        preset = panel.get_by_label('Optional set of process names')
        route = panel.get_by_label('Where to add these names')
        direct = panel.get_by_role('textbox', name='Direct TCP without the exit', exact=True)
        trust = panel.get_by_label('I trust these personal proxies for this operation.')
        save = button(panel, 'Save application profile')
        notices = []
        self.page.on('dialog', lambda d: (notices.append(d.message), d.accept()))
        for label, names in [
                ('Steam and Discord on macOS', ['steam_osx', 'Discord']),
                ('BitTorrent clients on Windows', ['qbittorrent.exe', 'transmission-qt.exe']),
                ('BitTorrent clients on macOS', ['qbittorrent', 'Transmission']),
                ('BitTorrent clients on Linux',
                 ['qbittorrent', 'transmission-gtk', 'transmission-qt', 'transmission-daemon'])]:
            direct.fill('')
            preset.select_option(label=label)
            route.select_option(label='Direct TCP without the exit')
            expect(direct).to_have_value('')
            button(panel, 'Add names to the list').click()
            expect(direct).to_have_value('\n'.join(names))
            expect(save).to_be_disabled()
            notices.clear()
            trust.check()
            with self.page.expect_download() as downloaded:
                save.click()
            self.assertTrue(any('\n'.join(names) in prompt for prompt in notices))
            rules = json.loads(downloaded.value.path().read_bytes())['rules']
            self.assertEqual([r for r in rules if r.endswith(',DIRECT')],
                             ['PROCESS-NAME,' + name + ',DIRECT' for name in names])
            self.assertEqual(rules[-1], 'MATCH,REJECT')
            expect(trust).not_to_be_checked()
