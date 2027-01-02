"""What the page says and offers where people have stumbled: a reason in words, and the next step beside it."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from tests.support import web_support as ws
from tests.support.offline_guard import offline_network
from tests.web.test_proxies48_browser import _seed_export

COUNTRIES = tuple((f'http://192.0.2.{number}:8080', 'DE' if number % 2 else 'NL') for number in range(1, 21))


class Answers(unittest.TestCase):
    """What the page gets from the program."""

    def setUp(self):
        self.enterContext(offline_network())
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)

    def test_a_folder_that_is_busy_for_a_moment_is_not_called_an_old_preview(self):
        from proxy_workbench.base.maintenance import DataBusy
        with mock.patch.object(type(self.server.app), 'backup_create', side_effect=DataBusy('busy now')):
            reply = self.server.client.post('/api/maintenance/backup', json={})
        self.assertEqual((reply.status_code, reply.json()['code']), (409, 'busy'))


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Page(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        _seed_export(self.home, proxies=COUNTRIES)
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        self.context = chrome.new_context(locale='ru-RU', service_workers='block', viewport=dict(width=1280, height=900))
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.page.set_default_timeout(8000)
        failures = []
        self.page.on('pageerror', lambda error: failures.append(str(error)))
        self.addCleanup(self.assertEqual, failures, [])

    def open(self, tab, lang='ru', level='expert', started=True):
        self.page.add_init_script(f"localStorage.setItem('proxy-workbench-lang', '{lang}');")
        self.page.goto(self.url + '#' + tab)

    def shot(self, name):
        if folder := os.environ.get('SHOTS'):
            self.page.screenshot(path=f'{folder}/{name}.png')

    def test_a_source_that_failed_says_why_and_not_half_a_code(self):
        self.open('sources')
        self.page.wait_for_function('typeof renderSources === "function"')
        text = self.page.evaluate("""() => {
          renderSources({sources: [
            {source: 1, rows: 0, complete: false, error: 'SOURCE_PRIVATE_DESTINATION'},
            {source: 2, rows: 0, complete: false, error: 'SOURCE_QUARANTINED'},
            {source: 3, rows: 7, blocked: 7, invalid: 0, complete: true}]}, ['a.example', 'b.example', 'c.example']);
          return [...document.querySelectorAll('#source-rows tr')].map(row => row.innerText);
        }""")
        self.assertIn('Источник указывает на служебный адрес', text[0])
        self.assertIn('разрешите локальные адреса', text[0])
        self.assertIn('дала ему отдохнуть', text[1])
        self.assertNotIn('…', ''.join(text))
        self.assertIn('В чёрном списке', text[2])

    def test_a_busy_folder_leaves_the_preview_of_an_import_alone(self):
        self.open('sources')
        self.page.wait_for_function('typeof previewOver === "function"')
        self.assertEqual(self.page.evaluate("[previewOver({status: 409, code: 'busy'}), previewOver({status: 409, code: 'preview_expired'}), previewOver({status: 400})]"),
                         [False, True, False])

    def test_a_small_computer_is_offered_the_calm_way_and_nothing_is_switched_over(self):
        from playwright.sync_api import expect
        small = dict(recommended_workers=8, fd_slots=None, on_battery=True)
        with mock.patch('proxy_workbench.proxies.jobs.eco.recommendation', return_value=small):
            self.page.add_init_script("localStorage.setItem('proxy-workbench-start-tab-v1', 'scan'); localStorage.setItem('proxy-workbench-advanced-v1', 'no')")
            self.open('scan')
            offer = self.page.locator('#eco-offer')
            expect(offer).to_contain_text('не больше 8 адресов')
            self.assertFalse(getattr(self.server.app, 'eco_enabled', False))
            self.shot('eco-offer')
            offer.get_by_role('button', name='Включить экономный режим').click()
            expect(offer).to_contain_text('Экономный режим включён')
            self.assertTrue(self.server.app.eco_enabled)
            offer.get_by_role('button', name='Выключить').click()
            expect(offer.get_by_role('button', name='Включить экономный режим')).to_be_visible()

    def test_a_strong_computer_sees_no_offer(self):
        from playwright.sync_api import expect
        with mock.patch('proxy_workbench.proxies.jobs.eco.recommendation', return_value=dict(recommended_workers=32, fd_slots=None, on_battery=False)):
            self.page.add_init_script("localStorage.setItem('proxy-workbench-start-tab-v1', 'scan'); localStorage.setItem('proxy-workbench-advanced-v1', 'no')")
            self.open('scan')
            expect(self.page.locator('#eco-advice')).to_contain_text('32')
            expect(self.page.locator('#eco-offer')).to_be_hidden()


if __name__ == '__main__':
    unittest.main()
