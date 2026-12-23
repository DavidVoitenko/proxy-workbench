"""Gateway login, start guide, source catalog and the menu, as a person who works with proxy lists sees them."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import httpx

from proxy_workbench.web.panels import OwnerPanelsMixin
from tests.proxies.checks import test_personal_browser as browser
from tests.support import web_support as ws
from tests.support.gateway_support import export_row, write_export
from tests.gateway.rotation.test_rotation_settings import Case

NAV = '<button class="nav" data-tab="unblock"'
LANGUAGES = 'en ru uk de es fr pt it pl tr zh ja'.split()


class Page(unittest.TestCase):
    def test_menu_offers_a_connection_only_with_the_desktop_host(self):
        fixture = ws.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(fixture.close)
        self.assertIn(NAV + ' data-unavailable hidden', fixture.client.get('/').text)
        with mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True):
            page = fixture.client.get('/').text
        self.assertIn(NAV, page)
        self.assertNotIn('data-unavailable', page)

    def test_start_guide_speaks_every_language_of_the_interface(self):
        source = (ws.APP_JS.parent / 'start-guide.js').read_text(encoding='utf-8')
        labels = source[source.index('const labels = {'):source.index("let route = ''")]
        found = json.loads(ws.node_ok(labels + '\nconsole.log(JSON.stringify(labels))'))
        self.assertEqual(set(found), set(LANGUAGES))
        names = {key: sorted(part.split('}')[0] for part in text.split('{')[1:]) for key, text in found['en'].items()}
        for code, texts in found.items():
            self.assertEqual(texts.keys(), names.keys(), code)
            self.assertTrue(all(text.strip() for text in texts.values()), code)
            for key in ('failed', 'export', 'preview'):
                self.assertEqual(sorted(part.split('}')[0] for part in texts[key].split('{')[1:]), names[key], (code, key))
            if code != 'en':
                same = [key for key, text in texts.items() if text == found['en'][key]]
                self.assertEqual(same, [], code)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Browser(unittest.TestCase):
    button = staticmethod(browser.PersonalBrowser.button)
    exit = Case.exit

    def setUp(self):
        from playwright.sync_api import expect
        browser.PersonalBrowser.setUp(self)
        self.page.set_default_timeout(60000)
        expect.set_options(timeout=60000)
        self.addCleanup(expect.set_options, timeout=5000)

    def tab(self, name):
        self.page.locator(f'button.nav[data-tab={name}]').click()

    def test_gateway_shows_what_an_application_needs_and_forgets_it_after_stop(self):
        from playwright.sync_api import expect
        working = self.exit()
        write_export(self.home, [working.url])
        self.server.app.gateway_bind = dict(host='127.0.0.1', port=0)
        self.server.client.post('/api/gateway/start', json={}).raise_for_status()
        self.page.context.grant_permissions(['clipboard-read', 'clipboard-write'])
        self.tab('gateway')
        page, access, token = self.page, self.page.locator('#gateway-access'), self.server.app.gateway.token
        ws.unfold(page, 'gateway')
        hint = page.locator('[data-i18n="gateway.accessHint"]')
        expect(hint).to_be_visible()
        for words in ('HTTP 407', 'stays the same after a restart', '--gateway-token'):
            expect(hint).to_contain_text(words)
        expect(page.locator('#gateway-login')).to_have_text('workbench')
        expect(page.locator('#connect-access')).to_be_visible()
        expect(page.locator('#gw-pool-size')).to_have_text('1')
        self.assertNotIn(token, page.locator('#page-gateway').inner_text())
        self.button(access, 'Show password').click()
        expect(page.locator('#gateway-password')).to_have_text(token)
        copied = []
        for name in ('copy-gateway-login', 'copy-gateway-password'):
            page.locator('#' + name).click()
            page.wait_for_timeout(200)
            copied.append(page.evaluate('navigator.clipboard.readText()'))
        address = page.locator('#gateway-address').inner_text()
        with httpx.Client(proxy=f'http://{copied[0]}:{copied[1]}@{address}', trust_env=False) as client:
            self.assertEqual(client.get('http://shop.example/').status_code, 200)
        with httpx.Client(proxy=f'http://{address}', trust_env=False) as client:
            self.assertEqual(client.get('http://shop.example/').status_code, 407)
        page.once('dialog', lambda dialog: dialog.accept())
        self.button(access, 'New password').click()
        expect(page.locator('#gateway-password')).to_have_text('••••••••')
        self.button(access, 'Show password').click()
        expect(page.locator('#gateway-password')).not_to_contain_text(token)
        token = self.server.app.gateway.token
        expect(page.locator('#gateway-password')).to_have_text(token)
        self.button(access, 'Hide password').click()
        expect(page.locator('#gateway-password')).not_to_contain_text(token)
        self.assertIn('workbench:PASSWORD@', page.locator('#gw-curl-code').text_content())
        self.assertIn(f'workbench:{token}@{address}', page.locator('#gw-copy-curl').get_attribute('data-copy-text'))
        page.locator('#shell-gateway-switch-row button:visible, #connect-disconnect:visible').click()
        expect(page.locator('.gateway-status-badge')).to_have_text('Offline')
        expect(page.locator('#gw-pool-size')).to_have_text('0')
        expect(access).to_be_hidden()

    def test_catalog_heading_stays_inside_its_card(self):
        page = self.page
        ws.unfold(page, 'sources')
        page.wait_for_selector('#catalog-list .catalog-row')
        for width in (1280, 1100, 1440):
            page.set_viewport_size(dict(width=width, height=900))
            page.wait_for_timeout(200)
            self.assertEqual(page.evaluate("""(() => {
                const box = item => item.getBoundingClientRect(), head = document.querySelector('.catalog-head');
                const list = document.querySelector('#catalog-list'), row = list.querySelector('.catalog-row');
                const edges = item => [...item.children].map(cell => Math.round(box(cell).left));
                // The choice stands in the second line of a source and needs no name above it.
                const names = [...head.children].filter(cell => cell.checkVisibility());
                return [names.length === 5 && box(names[4]).right <= box(head.closest('.card')).right,
                  list.scrollWidth <= list.clientWidth, JSON.stringify(edges(head).slice(0, 5)) === JSON.stringify(edges(row).slice(0, 5))];
            })()"""), [True, True, True], width)

    def test_menu_without_the_desktop_host(self):
        from playwright.sync_api import expect
        self.page.evaluate("localStorage.setItem('proxy-workbench-start-tab-v1', 'unblock')")
        for address in ('', '#unblock'):
            self.page.goto('about:blank')
            self.page.goto(str(self.server.client.base_url) + address)
            expect(self.page.locator('#page-scan')).to_be_visible()
            expect(self.page.locator('button.nav[data-tab=unblock]')).to_be_hidden()
            expect(self.page.locator('#page-unblock')).to_be_hidden()
            expect(self.page.locator('#start-tab-field')).to_be_hidden()
            expect(self.page.locator('#first-run')).to_be_hidden()

    def test_a_failed_address_shows_why(self):
        from playwright.sync_api import expect
        rows = [ws.measurement('http://192.0.2.1:80')] + [
            dict(ws.measurement(f'http://192.0.2.{n}:80', error=code), published=False)
            for n, code in ((2, 'UNREACHABLE'), (3, 'HTTP_403'))]
        server = ws.ServerFixture(ws.build_data(rows, case=self))
        self.addCleanup(server.close)
        self.page.context.unroute('**/*')
        self.page.goto(str(server.client.base_url) + '#results')
        tab = self.page.locator('#results-view-tabs [data-view=failed]')
        expect(tab.locator('.view-count')).to_have_text('2')
        tab.click()
        table = self.page.locator('#result-rows')
        expect(table.locator('tr', has_text='192.0.2.2')).to_contain_text('Address accepts no connection')
        expect(table.locator('tr', has_text='192.0.2.3')).to_contain_text('HTTP 403')
        expect(table).not_to_contain_text('192.0.2.1')

    def test_results_lead_to_the_connection_page_and_start_nothing(self):
        from playwright.sync_api import expect
        opener = self.page.locator('#results-connect')
        write_export(self.home, [], rows=[export_row('http://192.0.2.1:80')])
        self.tab('results')
        expect(self.page.locator('#export')).to_be_enabled()
        expect(opener).to_be_hidden()       # No desktop host here, so there is nowhere to lead.
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        asked = []
        self.page.route('**/api/unblock', lambda route: (asked.append(route.request.post_data_json['action']), route.fulfill(
            json=dict(ok=True, session=dict(phase='stopped'), nodes=[], subscriptions=[], tools={}, jobs=[], events=[],
                      options={}))))
        self.page.reload()
        self.tab('results')
        self.page.evaluate("window.openFoundProxies = () => { window.wasOpened = currentTab; }")
        expect(opener).to_have_text('Connect the computer through these')
        opener.click()
        expect(self.page.locator('#page-unblock')).to_be_visible()
        self.assertEqual(self.page.evaluate('window.wasOpened'), 'unblock')
        self.assertLessEqual(set(asked), {'state'})


if __name__ == '__main__':
    unittest.main()
