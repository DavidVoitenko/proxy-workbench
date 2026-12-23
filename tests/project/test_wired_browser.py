"""Opt-in Chrome check of the sections that open the rotation, antidetect, IPv6 and app-testing tools."""
import os
from pathlib import Path
import unittest

from tests.proxies.checks import test_personal_browser as browser
from tests.support.gateway_support import export_row, write_export
from tests.proxies.export.test_antidetect import Browser as Vendor
from tests.gateway.rotation.test_rotation_settings import Case
from tests.support.web_support import unfold

SHOTS = os.environ.get('PROXY_WORKBENCH_TEST_SHOTS')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class WiredBrowser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)
    exit, get = Case.exit, staticmethod(Case.get)

    def setUp(self):
        from playwright.sync_api import expect
        browser.PersonalBrowser.setUp(self)
        self.page.set_default_timeout(60000)
        expect.set_options(timeout=60000)
        self.addCleanup(expect.set_options, timeout=5000)

    def tab(self, name):
        self.page.locator(f'button.nav[data-tab={name}]').click()

    def shot(self, name, locator=None):
        if SHOTS:
            (locator or self.page).screenshot(path=str(Path(SHOTS) / f'{name}.png'))

    def find(self, words):
        """Open a tool the way a person does, through the search."""
        # The page reads its settings first, and only then the button works.
        opener, query = self.page.locator('#open-tool-finder'), self.page.locator('#tool-finder-query')
        self.page.wait_for_function("document.getElementById('open-tool-finder').onclick !== null")
        opener.click()
        query.fill(words)
        self.page.locator('#tool-finder-results button').first.click()

    def own(self):
        """Two own proxies, one with a login."""
        area = self.server.client
        ticket = area.post('/api/personal/preview', json=dict(
            text='http://192.0.2.1:80\nsocks5h://me:private-word@192.0.2.2:1080')).json()['ticket']
        area.post('/api/personal/import', json=dict(ticket=ticket, storage='session')).raise_for_status()

    def test_rotation_is_switched_on_counts_and_changes_now(self):
        from playwright.sync_api import expect
        refusing, working = self.exit(403), self.exit()
        write_export(self.home, [refusing.url, working.url])
        self.server.app.gateway_bind = dict(host='127.0.0.1', port=0)
        self.server.app.gateway_token = None
        self.server.client.post('/api/gateway/start', json={}).raise_for_status()
        port = self.server.app.gateway.port
        self.find('change exit automatically')
        area = self.page.locator('#exit-rotation')
        expect(area.locator('h2')).to_be_focused()
        expect(area).to_contain_text('With HTTPS the gateway cannot see the page')
        now, enabled = self.button(area, 'Change now'), area.get_by_label('Turn on automatic change')
        expect(enabled).not_to_be_checked()
        expect(now).to_be_disabled()
        enabled.check()
        area.get_by_label('Only for these sites').fill('shop.example')
        area.get_by_label('Order of proxies').select_option(label='Free → My own → Paid')
        self.button(area, 'Save settings').click()
        expect(area).to_contain_text('Set a daily limit for paid proxies')
        area.get_by_label('Order of proxies').select_option(label='Free')
        expect(area.get_by_label('Paid proxies: connections a day')).to_be_hidden()
        self.button(area, 'Save settings').click()
        expect(area).to_contain_text('The settings stay after a restart')
        self.assertEqual([self.get(port) for _ in range(3)], [200] * 3)
        expect(now).to_be_enabled()
        now.click()
        expect(area).to_contain_text('The next connection will use another proxy')
        expect(area.locator('#exit-rotation-counters')).to_contain_text('refusals: 1')
        self.shot('rotation', area)
        self.page.reload()
        expect(area.get_by_label('Turn on automatic change')).to_be_checked()
        expect(area.get_by_label('Only for these sites')).to_have_value('shop.example')

    def test_antidetect_opens_from_the_results_with_reasons(self):
        from playwright.sync_api import expect
        write_export(self.home, [], rows=[export_row('http://192.0.2.1:80', 'DE'),
                                          export_row('socks4://192.0.2.3:1080')])
        self.tab('results')
        unfold(self.page, 'results')
        self.page.locator('#results-antidetect').click()
        dialog = self.page.locator('#antidetect-dialog')
        expect(dialog.locator('#antidetect-browser')).to_have_value('adspower')
        self.button(dialog, 'Preview').click()
        expect(dialog).to_contain_text('Ready: 1. Left out: 1.')
        expect(dialog.locator('#antidetect-rows')).to_contain_text('the browser does not accept this type of proxy')
        self.shot('antidetect', dialog)
        with self.page.expect_download() as saved:
            self.button(dialog, 'Save file').click()
        self.assertEqual(Path(saved.value.path()).read_text(), 'http://192.0.2.1:80{DE}\n')
        self.assertEqual(saved.value.suggested_filename, 'proxies-adspower.txt')

    def test_own_proxies_go_through_the_api_after_a_question(self):
        from playwright.sync_api import expect
        vendor = Vendor('adspower')
        self.addCleanup(vendor.close)
        self.own()
        self.page.reload()
        unfold(self.page, 'sources')
        area = self.page.locator('#personal-proxies')
        self.button(area, 'My proxies').click()
        opener = area.locator('#personal-antidetect')
        expect(opener).to_be_disabled()
        area.locator('thead input[type=checkbox]').check()
        opener.click()
        dialog = self.page.locator('#antidetect-dialog')
        expect(dialog.get_by_label('Which proxies')).to_contain_text('Selected: 2')
        dialog.locator('summary').click()
        dialog.get_by_label('API address').fill(f'127.0.0.1:{vendor.port}')
        self.button(dialog, 'Check what will be added').click()
        expect(dialog).to_contain_text('Will be added: 2.')
        self.assertEqual(vendor.writes, [])
        questions = []
        self.page.once('dialog', lambda box: (questions.append(box.message), box.accept()))
        self.button(dialog, 'Add to the browser').click()
        expect(dialog).to_contain_text('Added: 2. Already there: 0. Not added: 0.')
        self.assertEqual(questions, ['Add proxies to AdsPower: 2?'])
        self.assertIn('private-word', [item['password'] for item in vendor.proxies.values()])
        expect(dialog).not_to_contain_text('private-word')

    def test_group_ports_open_the_same_dialog(self):
        from playwright.sync_api import expect
        self.tab('gateway')
        unfold(self.page, 'gateway')
        self.page.locator('#groups-antidetect').click()
        dialog = self.page.locator('#antidetect-dialog')
        expect(dialog.get_by_label('Which proxies')).to_have_value('groups')
        expect(dialog).to_contain_text('only while Workbench is open')

    def test_ipv6_files_and_the_line_for_own_proxies(self):
        from playwright.sync_api import expect
        self.find('own proxy ipv6 addresses')
        area = self.page.locator('#ipv6-prefix')
        area.get_by_label('IPv6 prefix').fill('2a01:4f8:1:2::5/64')
        self.button(area, 'Show what will change').click()
        expect(area).to_contain_text('ip -6 route replace local')
        downloads = []
        self.page.on('download', lambda item: downloads.append(item))
        self.button(area, 'Save install.sh and rollback.sh').click()
        self.button(area, 'Show the line').click()
        expect(area.locator('#ipv6-prefix-entry')).to_contain_text('@127.0.0.1:1080')
        self.assertEqual({item.suggested_filename for item in downloads}, {'install.sh', 'rollback.sh'})
        self.shot('ipv6', area)

    def test_search_finds_the_app_testing_command(self):
        from playwright.sync_api import expect
        self.find('burp')
        area = self.page.locator('#appsec-tools')
        expect(area.locator('summary')).to_be_focused()
        area.get_by_label('Tool').select_option('zap')
        area.get_by_label('Your site').fill('shop.example.test"; rm -rf ~')
        area.get_by_label('Workbench port').fill('8901')
        expect(area.locator('#appsec-command')).to_have_text(
            'proxy-workbench appsec-tools --tool zap --port 8901 --target "shop.example.testrm-rf" --output ./appsec-zap')

    def test_sections_change_language_with_the_page(self):
        from playwright.sync_api import expect
        self.page.evaluate("localStorage.setItem(LANG_KEY, 'ru')")
        self.page.reload()
        self.tab('gateway')
        unfold(self.page, 'gateway')
        area = self.page.locator('#exit-rotation')
        expect(area.locator('h2')).to_have_text('Менять выход автоматически')
        expect(self.button(area, 'Сменить сейчас')).to_be_visible()
        self.shot('rotation-ru', area)
        self.page.locator('#groups-antidetect').click()
        expect(self.page.locator('#antidetect-heading')).to_have_text('Прокси для антидетект-браузера')
        self.shot('antidetect-ru', self.page.locator('#antidetect-dialog'))


if __name__ == '__main__':
    unittest.main()
