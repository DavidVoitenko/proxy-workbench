"""Real local clients for the new pinned YAML and saved client review workflows."""
import json
import os
import sys
import unittest

from proxy_workbench.base import file_vault
from tests.vpn.clients import test_node221 as clash, test_selected226 as selected
from tests.proxies.providers import test_exit_sample_tls as echo
from tests.proxies.own import test_groups227 as saved_clients
from tests.proxies.checks import test_teams218 as teams
from tests.proxies.own import test_vaultqueue213 as saved
from tests.web.test_quick_start_browser import QuickStartFixture


native = selected.native


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get(native._ARCHIVE)
                     and os.environ.get(native._SING), 'requires pinned Mac cores')
class YamlClients(unittest.TestCase):
    setUp = native.NativeClients.setUp
    cli = native.NativeClients.cli
    launch = native.NativeClients.launch
    publisher = selected.NativeSelection.publisher

    def test_pinned_yaml_live_checks_selection_and_authenticated_http_and_socks(self):
        # Use exactly the same HTTPS issuer, services and client checks as
        # the URI-list workflow, replacing the data on disk before preview.
        lines = ['proxies:']
        for template, inbound in zip(clash._ROWS[:3], self.peer['inbounds'], strict=True):
            key = 'sni' if template['type'] == 'trojan' else 'servername'
            row = template | {'server': native._HOST, 'port': inbound['listen_port'], key: 'proxy.test'}
            lines.append('  - type: ' + row.pop('type'))
            lines.extend(f'    {name}: {json.dumps(value)}' for name, value in row.items())
        self.conf.write_text('\n'.join(lines) + '\n')
        selected.NativeSelection.test_private_https_list_through_mihomo_and_authenticated_clients(self)


@unittest.skipUnless(file_vault.supported(), 'encrypted storage required')
class SavedClients(QuickStartFixture):
    post = saved.SavedGroup.post
    save = saved_clients.ClientChecks.save

    def test_recheck_before_resume_and_after_country_change(self):
        from playwright.sync_api import expect

        self.desk = self.app.personal
        self.desk.handle('vault-create', dict(password=saved.PHRASE, confirm=True))
        plan = teams.prepare(self)
        previous = self.save(plan, plan['exits'])
        self.open()
        self.page.locator('button[data-tab="sources"]').click()
        card = self.page.locator('#scrapoxy-import')

        def click(name):
            card.get_by_role('button', name=name, exact=True).click()

        click('Import my exported list')
        click('Open saved Scrapoxy group')
        recheck = card.get_by_role('button', name='Recheck saved clients')
        resume = card.get_by_role('button', name='Resume saved clients')
        expect(recheck).to_be_disabled()
        card.get_by_label('Saved check profile').select_option(index=1)
        expect(recheck).to_be_enabled()
        messages = []
        self.page.once('dialog', lambda dialog: (messages.append(dialog.message), dialog.dismiss()))
        recheck.click()
        self.assertIn('workbench-1', messages[0])
        self.assertIn('workbench-2', messages[0])
        self.assertIn('127.0.0.1:' + str(previous['port']), messages[0])
        self.assertIn(teams.PROFILE['target'], messages[0])
        self.assertEqual(len(self.a.requests), 1)
        for n, code in enumerate((echo.IP_A, echo.IP_B), 2):
            self.a.answers.append((200, echo.IP_A.encode()))
            self.b.answers.append((200, code.encode()))
            self.page.once('dialog', lambda dialog: dialog.accept())
            recheck.click()
            if n == 2:
                expect(resume).to_be_disabled()
            else:
                expect(resume).to_be_enabled()
            expect(recheck).to_be_enabled()
            self.assertIsNone(self.desk.listener)
            self.assertEqual([len(s.requests) for s in (self.a, self.b)], [n, n])
        self.page.once('dialog', lambda dialog: dialog.accept())
        resume.click()
        expect(card.get_by_role('button', name='Stop private gateway')).to_be_visible()
        for row in previous['profiles']:
            self.assertNotIn(row['password'], card.inner_text())
        self.page.once('dialog', lambda dialog: dialog.accept())
        click('Stop private gateway')
        expect(resume).to_be_enabled()
