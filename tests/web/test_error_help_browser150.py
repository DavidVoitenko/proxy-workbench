"""Recent errors in Chrome and WebKit, with a disposable Desk and an in-page clipboard."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import unittest

from tests.support import web_support
from tests.support.offline_guard import offline_network


SAMPLE = '["http://DemoLogin:DemoSecret@192.0.2.18:8222/?key=DemoKey"'
FILENAME = 'PrivateFilename.json'


class ErrorHelpBrowser(unittest.TestCase):
    def open_desk(self, engine):
        from playwright.sync_api import sync_playwright

        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        web_support.core.open_db(home / 'proxies.sqlite3').close()
        server = web_support.ServerFixture(home)
        self.addCleanup(server.close)
        server.app.personal._factory = lambda: None
        server.app.personal.schedule.background = False
        self.base = f'http://127.0.0.1:{server.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        if engine == 'webkit':
            browser = playwright.webkit.launch(
                headless=True, executable_path=os.environ.get('PROXY_WORKBENCH_TEST_WEBKIT_EXECUTABLE'))
        else:
            browser = playwright.chromium.launch(channel='chrome', headless=True, args=[
                '--disable-background-networking', '--disable-sync', '--disable-component-update',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(browser.close)
        context = browser.new_context(locale='en-US', service_workers='block')
        self.addCleanup(context.close)
        context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(self.base)
                      else route.abort())
        context.add_init_script("""Object.defineProperty(navigator, 'clipboard', {
            value: {writeText: async text => {
                if (window.denyCopy) throw new Error('fixture refusal');
                window.reportCopy = text;
            }}
        });""")
        self.page = context.new_page()
        self.page.set_default_timeout(10000)
        failures = []
        self.page.on('pageerror', lambda error: failures.append(type(error).__name__))
        self.addCleanup(self.assertEqual, failures, [])

    def import_invalid_file(self):
        from playwright.sync_api import expect

        page = self.page
        preview = self.base + 'api/import/preview'
        calls = []
        page.on('request', lambda request: calls.append(request.method) if request.url == preview else None)
        page.goto(self.base + '#sources', wait_until='domcontentloaded')
        opener = page.locator('#recent-errors')
        expect(opener).to_be_hidden()
        page.locator('#import-format').select_option('json')
        with page.expect_response(preview) as failed:
            page.locator('#import-source-file').set_input_files(
                dict(name=FILENAME, mimeType='application/json', buffer=SAMPLE.encode()))
        self.assertEqual(failed.value.request.post_data_json['text'], SAMPLE)
        self.assertEqual(failed.value.status, 400)
        self.assertEqual(failed.value.json()['code'], 'E_IMPORT_FORMAT')
        expect(opener).to_have_text('Recent errors (1)')
        return preview, calls

    def check_private_data(self, text):
        for marker in ('DemoLogin', 'DemoSecret', '192.0.2.18', 'DemoKey', FILENAME, 'PrivateCode',
                       'PrivateTrace', '/private/example', 'private.invalid', '/api/import/preview'):
            self.assertNotIn(marker, text)

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_import_error_language_copy_and_tab_lifetime(self):
        from playwright.sync_api import expect

        self.open_desk('chrome')
        page = self.page
        preview, calls = self.import_invalid_file()
        opener = page.locator('#recent-errors')
        dialog = page.locator('#recent-errors-dialog')
        current = dialog.locator('details[open]')
        with page.expect_response(preview) as repeated:
            page.locator('#import-preview').click()
        self.assertEqual(repeated.value.status, 400)
        opener.click()
        expect(current).to_contain_text('Import and sources · File or source not recognised')
        expect(current).to_contain_text('Check the format: TXT, CSV, JSON or URI.')
        expect(current).to_contain_text('E_IMPORT_FORMAT · HTTP 400 · Repeated 2 times')
        current.get_by_role('button', name='Copy report').click()
        expect(current.get_by_role('status')).to_have_text('Copied')
        english = json.loads(page.evaluate('window.reportCopy'))
        self.assertEqual(datetime.fromisoformat(english['time']).tzinfo, timezone.utc)
        self.assertEqual(english, dict(time=english['time'], area='import', code='E_IMPORT_FORMAT',
                                       http_status=400, import_line=None, occurrences=2,
                                       reason='File or source not recognised',
                                       next=current.locator('p').first.inner_text()))
        page.keyboard.press('Escape')
        expect(dialog).to_be_hidden()
        page.locator('#sidebar-lang-toggle').click()
        page.locator('#lang-menu [data-code=ru]').click()
        expect(opener).to_have_text('Недавние ошибки (1)')

        # Browsers may handle an actual 407 before fetch resolves. Return a
        # synthetic Response only for this preview, including untrusted prose.
        page.evaluate("""sample => {
            const original = window.fetch;
            window.fetch = (url, options) => {
                if (url !== '/api/import/preview') return original(url, options);
                window.fetch = original;
                return Promise.resolve(Response.json({
                    code:'PrivateCode', error:'PrivateTrace /private/example ' + sample,
                    line:7, url:'https://private.invalid/'
                }, {status:407}));
            };
        }""", SAMPLE)
        page.locator('#import-preview').click()
        expect(opener).to_have_text('Недавние ошибки (2)')
        page.locator('button.nav[data-tab=scan]').click()
        opener.click()
        expect(dialog).to_have_accessible_name('Подробности ошибок')
        expect(current).to_contain_text('HTTP 407 · авторизация прокси')
        expect(current).to_contain_text('Проверьте настройки доступа к прокси.')
        expect(current).to_contain_text('Запись №7')
        copy = current.get_by_role('button', name='Скопировать отчёт')
        copy.click()
        expect(current.get_by_role('status')).to_have_text('Скопировано')
        unknown = json.loads(page.evaluate('window.reportCopy'))
        self.assertEqual(unknown, dict(time=unknown['time'], area='import', code='UNCLASSIFIED',
                                       http_status=407, import_line=7, occurrences=1,
                                       reason='HTTP 407 · авторизация прокси',
                                       next='Проверьте настройки доступа к прокси.'))
        dialog.locator('summary').filter(has_text='Файл или источник не распознан').click()
        expect(current).to_have_count(1)
        expect(current).to_contain_text('Импорт и источники · E_IMPORT_FORMAT · HTTP 400 · Повторений — 2')
        expect(current).to_contain_text('Проверьте формат: TXT, CSV, JSON или URI.')
        page.evaluate('window.denyCopy = true')
        copy.click()
        manual = current.get_by_role('textbox', name='Технические сведения')
        expect(manual).to_be_focused()
        expect(current.get_by_role('status')).to_have_text('Выделите и скопируйте отчёт вручную.')
        self.assertTrue(manual.evaluate('el => el.readOnly && !el.selectionStart && el.selectionEnd === el.value.length'))
        raw = manual.input_value()
        self.assertEqual(json.loads(raw), dict(english, reason='Файл или источник не распознан',
                                                next=current.locator('p').first.inner_text()))
        self.check_private_data(dialog.inner_html() + raw)
        page.evaluate('window.denyCopy = false')
        copy.click()
        expect(current.get_by_role('status')).to_have_text('Скопировано')
        expect(current.locator('textarea')).to_be_hidden()
        expect(current.locator('textarea')).to_have_value('')
        self.assertEqual(page.evaluate('window.reportCopy'), raw)

        other = page.context.new_page()
        other.goto(self.base)
        # Wait until the second tab has its own working Desk session.
        other.locator('#import-collection option').first.wait_for(state='attached')
        expect(other.locator('#recent-errors')).to_be_hidden()
        other.close()
        page.bring_to_front()
        expect(dialog.locator('details')).to_have_count(2)
        dialog.get_by_role('button', name='Очистить список').click()
        expect(dialog).to_contain_text('Недавних ошибок нет.')
        expect(dialog.locator('details, textarea')).to_have_count(0)
        expect(opener).to_be_hidden()
        page.keyboard.press('Escape')
        self.assertEqual(calls, ['POST', 'POST'])

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_a_mistyped_key_is_explained_on_its_page_and_not_here(self):
        from unittest import mock

        from playwright.sync_api import expect
        from proxy_workbench.web.panels import OwnerPanelsMixin

        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.open_desk('chrome')
        state = dict(ok=True, core=dict(installed=True), session=dict(running=False, phase='stopped'), nodes=[],
                     subscriptions=[], tools={}, jobs=[], events=[], options={})
        self.page.route(self.base + 'api/unblock', lambda route: route.fulfill(
            json=state if route.request.post_data_json['action'] == 'state' else dict(ok=False, code='invalid_link')))
        self.page.goto(self.base + '#unblock')
        self.page.locator('#ob-text').fill('not a key')
        self.page.locator('#ob-add-run').click()
        expect(self.page.locator('#ob-main-message')).to_contain_text('does not look like a link or a proxy')
        expect(self.page.locator('#recent-errors')).to_be_hidden()
        # What the shell can explain, it still collects.
        self.page.evaluate("pwbErrorHelp.record('/api/unblock', 'LOCAL_DISCONNECTED')")
        expect(self.page.locator('#recent-errors')).to_have_text('Recent errors (1)')

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
    def test_chrome_error_locales(self):
        self.open_desk('chrome')
        self.check_error_locales()

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_WEBKIT') == '1', 'WebKit tests are opt-in')
    def test_webkit_error_locales(self):
        self.open_desk('webkit')
        self.check_error_locales()

    def check_error_locales(self):
        from playwright.sync_api import expect

        page = self.page
        # A request can fail at startup before the saved language pack arrives.
        pending = []
        page.add_init_script("localStorage.setItem('proxy-workbench-lang', 'uk')")
        page.route(self.base + 'i18n/uk.js', lambda route: pending.append(route))
        preview, calls = self.import_invalid_file()
        opener = page.locator('#recent-errors')
        dialog = page.locator('#recent-errors-dialog')
        pending.pop().continue_()
        page.wait_for_function("() => !!langDict('uk')")

        # Use a status without specific guidance to exercise the generic message.
        page.route(preview, lambda route: route.fulfill(status=418, json={
            'code': 'PrivateCode', 'error': 'PrivateTrace /private/example ' + SAMPLE,
            'line': 7, 'url': 'https://private.invalid/'}))
        page.locator('#import-preview').click()
        timestamps = {}
        for locale in 'uk en ru de es fr pt it pl tr zh ja'.split():
            if locale != 'uk':
                page.locator('#sidebar-lang-toggle').click()
                page.locator(f'#lang-menu [data-code={locale}]').click()
            expect(page.locator('html')).to_have_attribute('lang', locale)
            # Read the pack directly. Going through t() could hide a missing key.
            labels = page.evaluate(r"""locale => Object.fromEntries(
                Object.entries(langDict(locale)).filter(([key]) =>
                    /^(workspace\.(helpErrors|issue|failure\.E_IMPORT_FORMAT)\.|results\.copied$|fix\.first$)/.test(key))
            )""", locale)
            help_key = 'workspace.helpErrors.'
            expect(opener).to_have_text(labels[help_key + 'open'].replace('{count}', '2'))
            opener.click()
            expect(dialog).to_have_accessible_name(labels[help_key + 'title'])
            expect(dialog.locator('details')).to_have_count(2)
            for code, status, line, reason_key, action_key in (
                ('UNCLASSIFIED', 418, 7, help_key + 'unknown', help_key + 'report'),
                ('E_IMPORT_FORMAT', 400, None, 'workspace.failure.E_IMPORT_FORMAT.title',
                 'workspace.failure.E_IMPORT_FORMAT.action'),
            ):
                reason, action = labels[reason_key], labels[action_key]
                if code == 'E_IMPORT_FORMAT':
                    dialog.locator('summary').filter(has_text=reason).click()
                current = dialog.locator('details[open]')
                expect(current).to_have_count(1)
                expect(current.locator('summary')).to_contain_text(labels[help_key + 'import'] + ' · ' + reason)
                expect(current.locator('p').first).to_have_text(action)
                expect(current).to_contain_text(f'{code} · HTTP {status}')
                if line:
                    expect(current).to_contain_text(labels['fix.first'].replace('{line}', str(line)))
                copy = current.get_by_role('button', name=labels['workspace.issue.copy'], exact=True)
                page.evaluate('window.denyCopy = true')
                copy.click()
                manual = current.get_by_role('textbox', name=labels[help_key + 'code'])
                expect(manual).to_be_focused()
                expect(current.get_by_role('status')).to_have_text(labels['workspace.issue.manual'])
                self.assertTrue(manual.evaluate(
                    'el => el.readOnly && !el.selectionStart && el.selectionEnd === el.value.length'))
                raw = manual.input_value()
                report = json.loads(raw)
                self.assertEqual(report, dict(time=timestamps.setdefault(code, report['time']), area='import',
                                              code=code, http_status=status, import_line=line, occurrences=1,
                                              reason=reason, next=action))
                page.evaluate('window.denyCopy = false')
                copy.click()
                expect(current.get_by_role('status')).to_have_text(labels['results.copied'])
                expect(current.locator('textarea')).to_be_hidden()
                expect(current.locator('textarea')).to_have_value('')
                self.assertEqual(page.evaluate('window.reportCopy'), raw)
                self.check_private_data(dialog.inner_html() + page.locator('#import-note').inner_text() + raw)
            page.keyboard.press('Escape')
            expect(dialog).to_be_hidden()
            self.assertEqual(calls, ['POST', 'POST'], locale)
