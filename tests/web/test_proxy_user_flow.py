"""What a person who only works with proxy lists sees on the shipped pages."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from proxy_workbench.web.panels import OwnerPanelsMixin
from proxy_workbench.base.maintenance import exclusive_lock
from tests.support import web_support as ws
from tests.support.offline_guard import offline_network


class BusyFolder(unittest.TestCase):
    def test_a_held_data_folder_is_an_answer_and_not_a_dropped_connection(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        fixture = ws.ServerFixture(home)
        self.addCleanup(fixture.close)
        with exclusive_lock(home / 'workbench.lock'):
            reply = fixture.client.post('/api/collections', json=dict(name='Mine'))
        self.assertEqual((reply.status_code, reply.json()), (409, dict(code='busy', error='Данные уже используются другим процессом.')))
        self.assertEqual(fixture.client.post('/api/collections', json=dict(name='Mine')).status_code, 200)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Pages(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        home = ws.build_data([ws.measurement(f'http://192.0.2.{n}:8080', valid_for=9000) for n in range(1, 25)], case=self)
        self.fixture = ws.ServerFixture(home)
        self.addCleanup(self.fixture.close)
        self.url = f'http://127.0.0.1:{self.fixture.server.server_port}/'
        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        self.page = chrome.new_page(locale='ru-RU', service_workers='block', viewport=dict(width=1280, height=900))
        self.page.set_default_timeout(20000)

    def test_only_an_untouched_folder_is_asked_what_the_person_came_for(self):
        from playwright.sync_api import expect
        # Without the desktop host there is no connection to offer, and so no question.
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        fixture = ws.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(fixture.close)
        page, url = self.page, f'http://127.0.0.1:{fixture.server.server_port}/'
        page.goto(url)
        expect(page.locator('#first-run')).to_be_visible()
        settings = fixture.client.get('/api/settings').json()
        settings['targets'][0]['url'] = 'https://health.example/ready'
        self.assertEqual(fixture.client.post('/api/settings', json=settings).status_code, 200)
        page.goto('about:blank')
        with page.expect_response('**/api/defaults'):
            page.goto(url)
        page.wait_for_timeout(300)
        expect(page.locator('#quick-start')).to_have_attribute('open', '')
        expect(page.locator('#first-run')).to_be_hidden()

    def test_a_finished_check_and_its_controls_are_readable(self):
        from playwright.sync_api import expect
        page = self.page
        page.goto(self.url)
        expect(page.locator('.ticker-item').first).to_be_visible()
        expect(page.locator('#first-run')).to_be_hidden()
        # The rows used to share 110 pixels, so 24 of them showed half a letter each.
        self.assertTrue(page.evaluate("[...document.querySelectorAll('.ticker-item')].every(row => row.clientHeight >= 16)"))
        page.evaluate("""renderScanMonitor({running: false}, {phase: 'complete', checked: 8, candidates: 0, scope_candidates: 8},
                                           {id: 'a'}, {}, {})""")
        self.assertEqual(page.locator('#candidates').inner_text(), '8')
        self.assertEqual(page.locator('#percent').inner_text(), '100.0%')
        self.assertEqual(page.locator('#workspace-mode').get_attribute('title'), 'Расширенный режим')
        for width in (1280, 768, 360):
            with self.subTest(width=width):
                page.set_viewport_size(dict(width=width, height=900))
                page.evaluate("showTab('sources')")
                squeezed = page.evaluate("""[...document.querySelectorAll('#personal-proxies .button-row .button')].filter(
                    item => item.scrollWidth > item.clientWidth + 1 || item.getBoundingClientRect().right > innerWidth)
                    .map(item => item.innerText)""")
                self.assertEqual(squeezed, [])
                page.evaluate("showTab('scan')")
                self.assertTrue(page.evaluate("""document.querySelector('#add-target').getBoundingClientRect().bottom <=
                    document.querySelector('#targets').getBoundingClientRect().top"""))


if __name__ == '__main__':
    unittest.main()
