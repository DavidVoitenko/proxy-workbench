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
        self.page.wait_for_function('() => typeof renderSources === "function" && Boolean(document.querySelector("#page-sources")?.classList.contains("active"))')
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

    def test_the_filters_say_what_the_export_does_and_a_file_is_one_press_away(self):
        from playwright.sync_api import expect
        self.page.add_init_script("localStorage.setItem('proxy-workbench-start-tab-v1', 'scan'); localStorage.setItem('proxy-workbench-advanced-v1', 'no')")
        self.open('results')
        self.page.get_by_role('button', name='Сохранить файл').first.click()
        expect(self.page.locator('#shell-filters')).to_have_attribute('open', '')
        status = self.page.locator('#shell-export-status')
        expect(status).to_contain_text('Последний экспорт: 20')
        expect(self.page.locator('#export')).to_be_focused()
        self.shot('export-status')
        expect(self.page.get_by_text('Не больше в файле')).to_be_visible()

    def test_the_example_of_the_api_finds_proxies_of_every_kind(self):
        from playwright.sync_api import expect
        self.server.app.api_url = 'http://127.0.0.1:8765'
        self.open('gateway')
        expect(self.page.locator('#api-example')).to_have_text('http://127.0.0.1:8765/proxies?limit=50&format=txt')

    def test_after_the_first_key_the_next_one_only_reads_and_an_example_stands_there(self):
        from playwright.sync_api import expect
        self.server.app.api_url = 'http://127.0.0.1:8765'
        self.open('keys')
        self.page.locator('#keys-bootstrap').click()
        secret = self.page.locator('#keys-secret-value')
        expect(secret).not_to_be_empty()
        expect(self.page.locator('#keys-secret-warnings')).not_to_contain_text('the secret is shown once')
        ticked = self.page.evaluate("[...document.querySelectorAll('#keys-permissions [data-permission]')].filter(node => node.checked).map(node => node.value)")
        self.assertTrue(ticked)
        self.assertEqual([name for name in ticked if not name.startswith('read.')], [])
        example = self.page.locator('#keys-api-example code')
        expect(example).to_contain_text('/v1/results?country=<code>&limit=50')
        self.assertNotIn(secret.inner_text(), example.inner_text())
        expect(self.page.locator('#keys-purpose')).to_have_attribute('placeholder', 'читает опубликованный список')
        # Reloading after bootstrap must still pre-check read-only permissions.
        self.page.reload()
        expect(self.page.locator('#keys-create-card')).to_be_visible()
        reloaded_ticked = self.page.evaluate("[...document.querySelectorAll('#keys-permissions [data-permission]')].filter(node => node.checked).map(node => node.value)")
        self.assertTrue(reloaded_ticked)
        self.assertEqual([name for name in reloaded_ticked if not name.startswith('read.')], [])


    def test_the_simple_check_page_shows_how_many_and_labels_multiple_countries(self):
        from playwright.sync_api import expect
        self.page.add_init_script("localStorage.setItem('proxy-workbench-start-tab-v1', 'scan'); localStorage.setItem('proxy-workbench-advanced-v1', 'no')")
        self.open('scan')
        count = self.page.locator('#shell-count-select')
        expect(count).to_be_visible()
        expect(count).to_have_value('20')
        self.assertEqual(self.page.locator('#quick-count').input_value(), '20')
        count.select_option('50')
        expect(self.page.locator('#quick-count')).to_have_value('50')
        count.select_option('100')
        expect(self.page.locator('#quick-count')).to_have_value('100')
        self.page.locator('#quick-count').evaluate("el => { el.value = '35'; el.dispatchEvent(new Event('change', {bubbles: true})); }")
        expect(count).to_have_value('35')
        expect(self.page.locator('#quick-countries').locator('..')).to_contain_text('Несколько стран')

if __name__ == '__main__':
    unittest.main()
