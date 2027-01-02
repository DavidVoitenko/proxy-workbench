"""Opt-in Chrome tests for v4.8.0 proxies UI across en, de, and ar."""
from __future__ import annotations

from contextlib import closing
import datetime
import json
import os
from pathlib import Path
import re
import tempfile
import time
import unittest

from proxy_workbench.proxies.checks import engine
from proxy_workbench.proxies.export import programs, service as exportsvc
from proxy_workbench.proxies.sources import abandoned, desk
from tests.support import web_support as ws, workbench_support as fixtures
from tests.support.offline_guard import offline_network

CYRILLIC_RE = re.compile(r'[\u0400-\u04FF]')


PROXIES = (
    ('http://192.0.2.10:8080', 'DE'),
    ('socks5://192.0.2.11:1080', 'NL'),
    ('socks4://192.0.2.12:4145', 'FR'),
)


def _seed_export(home: Path, *, open_network: dict | None = None, proxies=PROXIES) -> list[dict]:
    now = time.time()
    with closing(engine.open_db(home / 'proxies.sqlite3')) as db:
        profile = fixtures.store_profile(db, ws.profile_id(), ws.PROFILE_CONFIG)
        for index, (proxy, country) in enumerate(proxies, 1):
            fixtures.add_candidate(db, proxy)
            fixtures.store_result(
                db,
                (profile, proxy, ws.measurement(proxy, country=country, latency=index * 15, age=1, now=now)),
            )
        db.commit()
        run_state = {'open_network': open_network} if open_network else {}
        engine.export(
            db, profile, home / 'exports',
            active_profile_path=home / 'last-profile.txt',
            run_state=run_state,
        )
    return list(exportsvc.load_snapshot(home / 'exports', now=time.time()).rows)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Proxies48BrowserTests(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright

        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.rows = _seed_export(self.home)
        self.server = ws.ServerFixture(self.home)
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        playwright = self.enterContext(sync_playwright())
        chrome = playwright.chromium.launch(
            channel='chrome',
            headless=True,
            args=[
                '--disable-background-networking',
                '--disable-sync',
                '--disable-component-update',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
                '--no-proxy-server',
            ],
        )
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block', accept_downloads=True)
        self.addCleanup(context.close)
        context.route(
            '**/*',
            lambda route: route.continue_() if route.request.url.startswith(self.url) else route.abort(),
        )
        # A browser without the window of the system for saving: the file goes to the downloads.
        context.add_init_script('delete window.showSaveFilePicker')
        self.page = context.new_page()
        self.page.set_default_timeout(12000)
        self.page_errors: list[str] = []
        self.console_errors: list[str] = []
        self.page.on('pageerror', lambda err: self.page_errors.append(str(err)))
        self.page.on(
            'console',
            lambda msg: self.console_errors.append(msg.text)
            if msg.type == 'error'
            and 'favicon' not in msg.text.lower()
            and "frame is sandboxed and the 'allow-scripts' permission is not set" not in msg.text
            else None,
        )
        self.addCleanup(self.assertEqual, self.console_errors, [])
        self.addCleanup(self.assertEqual, self.page_errors, [])

    def _open(self, tab: str, *, lang: str = 'en', advanced: bool = True, base_url: str | None = None):
        target = base_url or self.url
        if not self.page.url.startswith(target):
            self.page.goto(target)
        self.page.evaluate(
            """([lang, adv]) => {
              localStorage.setItem('proxy-workbench-lang', lang);
              localStorage.setItem('proxy-workbench-advanced-v1', adv);
            }""",
            [lang, 'yes' if advanced else 'no'],
        )
        self.page.goto(f'{target}#{tab}')
        self.page.reload()
        self.page.locator(f'#page-{tab}').wait_for(state='visible')

    def test_program_export_menu_skip_notes_and_download(self):
        from playwright.sync_api import expect

        self._open('results', lang='en')
        # Existing download buttons remain present.
        for name in ('proxies.txt', 'ranked.csv', 'ranked.json', 'proxy.pac', 'clash.yaml', 'singbox.json'):
            expect(self.page.locator(f'.results-tb-downloads .download-chip[data-download="{name}"]')).to_be_visible()

        select = self.page.locator('#program-export-select')
        expect(select).to_be_visible()
        expect(select).to_be_enabled()
        option_values = select.locator('option').evaluate_all('els => els.map(el => el.value)')
        self.assertEqual(option_values, ['', *[spec.key for spec in programs.PROGRAM_SPECS]])

        # No post-export command input exists on Results.
        self.assertEqual(self.page.locator('#page-results [id*="hook"], #page-results [id*="post-export"]').count(), 0)

        # An ordinary network gives no warning.
        expect(self.page.locator('#open-network-results')).to_be_hidden()
        expect(self.page.locator('#program-export-note')).to_be_hidden()
        expect(self.page.locator('#program-export-download')).to_be_disabled()

        # Squid skips socks5 and socks4.
        with self.page.expect_response(lambda r: '/api/export-program?format=squid' in r.url and r.status == 200):
            select.select_option('squid')
        note = self.page.locator('#program-export-note')
        expect(note).to_be_visible()
        expect(note).to_have_text('1 of 3 proxies are in the file. Left out: kinds the program does not take, SOCKS4 × 1, '
                                  'SOCKS5 × 1. Start Squid with this file, then enter http://127.0.0.1:3128 as the proxy '
                                  'where you need it.')

        # Download matches the unified renderer output byte-for-byte.
        with self.page.expect_response(lambda r: r.url.endswith('/api/download/program/squid')) as resp_info:
            with self.page.expect_download() as dl_info:
                self.page.locator('#program-export-download').click()
        resp = resp_info.value
        self.assertEqual(resp.status, 200)
        expected = programs.render_program('squid', self.rows).content
        self.assertEqual(resp.text(), expected)
        self.assertEqual(dl_info.value.suggested_filename, 'squid.conf')

        # Surge includes the form-only note.
        with self.page.expect_response(lambda r: '/api/export-program?format=surge' in r.url and r.status == 200):
            select.select_option('surge')
        expect(note).to_contain_text('Surge itself was not started for the check')
        # Restoring a copy throws away the profiles of the person, and the window says so before.
        select.select_option('zeroomega')
        expect(note).to_contain_text('replaces the profiles you have in ZeroOmega')

    def test_nothing_that_fits_means_no_file(self):
        from playwright.sync_api import expect

        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        _seed_export(home, proxies=(('socks4://192.0.2.12:4145', 'FR'),))
        server = ws.ServerFixture(home)
        self.addCleanup(server.close)
        url = f'http://127.0.0.1:{server.server.server_port}/'
        self.page.context.route('**/*', lambda route: route.continue_() if route.request.url.startswith((url, self.url))
                                else route.abort())
        self._open('results', lang='en', base_url=url)
        self.page.locator('#program-export-select').select_option('squid')
        expect(self.page.locator('#program-export-note')).to_contain_text(
            'None of your proxies fits Squid, so there is no file to save.')
        expect(self.page.locator('#program-export-download')).to_be_disabled()
        self.page.locator('#program-export-select').select_option('glider')
        expect(self.page.locator('#program-export-download')).to_be_enabled()

    def test_the_simple_view_offers_it_in_the_sheet_on_a_narrow_screen_too(self):
        from playwright.sync_api import expect

        for width, height in ((390, 844), (1280, 900)):
            with self.subTest(width=width):
                self.page.set_viewport_size({'width': width, 'height': height})
                self._open('results', lang='en', advanced=False)
                self.page.locator('#shell-filter').click()
                select = self.page.locator('#shell-filters #program-export-select')
                expect(select).to_be_visible()
                select.select_option('glider')
                expect(self.page.locator('#program-export-note')).to_contain_text('3 of 3 proxies are in the file.')
                with self.page.expect_download() as info:
                    self.page.locator('#program-export-download').click()
                self.assertEqual(info.value.suggested_filename, 'glider.conf')
                inside = self.page.evaluate('''() => {
                  const box = document.querySelector('#shell-filters').getBoundingClientRect();
                  return [...document.querySelectorAll('#program-export :not(option)')].every(node => {
                    const own = node.getBoundingClientRect();
                    return own.left >= box.left - 1 && own.right <= box.right + 1;
                  });
                }''')
                self.assertTrue(inside)

    def test_open_network_warning_visible_when_detected(self):
        from playwright.sync_api import expect

        open_home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        _seed_export(
            open_home,
            open_network={
                'detected': True,
                'opened': 3,
                'tested': 3,
                'prefilter_disabled': True,
                'advice_codes': ['portal', 'interception', 'prefilter_off', 'another_network'],
            },
        )
        open_server = ws.ServerFixture(open_home)
        self.addCleanup(open_server.close)
        open_url = f'http://127.0.0.1:{open_server.server.server_port}/'
        self.page.context.route(
            '**/*',
            lambda route: route.continue_()
            if route.request.url.startswith(open_url) or route.request.url.startswith(self.url)
            else route.abort(),
        )
        self._open('results', lang='en', base_url=open_url)
        warning = self.page.locator('#open-network-results')
        expect(warning).to_be_visible()
        expect(warning).to_contain_text('3 of 3')
        expect(warning).to_contain_text('sign in on the page of the Wi-Fi network')
        self.assertNotIn('--', warning.inner_text())
        # While the check runs, the same words stand on its own page, in both views.
        (open_home / 'gui-progress.json').write_text(json.dumps({
            'phase': 'done', 'open_network': {'detected': True, 'opened': 2, 'tested': 3}}), encoding='utf-8')
        for advanced in (True, False):
            self._open('scan', lang='en', base_url=open_url, advanced=advanced)
            during = self.page.locator('#open-network-scan')
            expect(during).to_be_visible()
            expect(during).to_contain_text('2 of 3')

    def test_abandoned_lists_bar_and_manual_pause(self):
        from playwright.sync_api import expect

        catalog_view = self.server.client.get('/api/source-catalog?limit=50').json()
        enabled_ids = [
            row['id'] for row in catalog_view['sources']
            if row.get('selected') and not row.get('download_disabled') and not row.get('custom')
        ]
        self.assertGreaterEqual(len(enabled_ids), 2)
        target_id = enabled_ids[0]
        other_id = enabled_ids[1]

        old_day = (datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=45)).isoformat()
        state_path = self.home / abandoned.STATE_FILE
        state_path.write_text(
            json.dumps({
                'schema': 1,
                'sources': {
                    target_id: {
                        'fingerprint': 'a' * 64,
                        'last_changed_at': time.time() - 45 * 86400,
                        'last_changed_day': old_day,
                        'last_checked_at': time.time(),
                    },
                },
            }),
            encoding='utf-8',
        )

        self._open('sources', lang='en')
        bar = self.page.locator('#catalog-abandoned-bar')
        expect(bar).to_be_visible()
        expect(bar).to_contain_text('Lists in use that have not changed for 30 days or more: 1.')
        expect(self.page.locator('#catalog-list')).to_contain_text('Has not changed for 45 days')

        self.page.locator('#catalog-show-abandoned').click()
        expect(self.page.locator('#catalog-list .catalog-row')).to_have_count(1)
        expect(self.page.locator('#catalog-state option:checked')).to_have_text('Not changed for a long time (1)')

        captured = {}

        def intercept_toggle(route):
            captured['body'] = json.loads(route.request.post_data or '{}')
            route.continue_()

        self.page.route('**/api/sources/toggle', intercept_toggle)
        with self.page.expect_response(lambda r: r.url.endswith('/api/sources/toggle') and r.status == 200):
            self.page.locator('#catalog-disable-abandoned').click()

        self.assertEqual(captured['body'], {'ids': [target_id], 'disabled': True})
        expect(bar).to_be_hidden()

        updated_settings = self.server.client.get('/api/settings').json()
        sel = updated_settings['source_selection']
        self.assertIn(target_id, sel['selected_ids'])
        self.assertIn(target_id, sel['download_disabled_ids'])
        self.assertIn(other_id, sel['selected_ids'])
        self.assertNotIn(other_id, sel['download_disabled_ids'])

    def test_languages_en_de_ar_have_no_cyrillic_leak_and_rtl_on_ar(self):
        from playwright.sync_api import expect

        catalog_view = self.server.client.get('/api/source-catalog?limit=10').json()
        target_id = next(
            row['id'] for row in catalog_view['sources']
            if row.get('selected') and not row.get('download_disabled') and not row.get('custom')
        )
        old_day = (datetime.datetime.now(datetime.timezone.utc).date() - datetime.timedelta(days=40)).isoformat()
        (self.home / abandoned.STATE_FILE).write_text(
            json.dumps({
                'schema': 1,
                'sources': {
                    target_id: {
                        'fingerprint': 'b' * 64,
                        'last_changed_at': time.time() - 40 * 86400,
                        'last_changed_day': old_day,
                        'last_checked_at': time.time(),
                    },
                },
            }),
            encoding='utf-8',
        )

        # An answer of the server: its own sentences are written in one language.
        row = {'offered': 5, 'measured': 3, 'passed': 1, 'failed': 1, 'unknown': 1, 'admitted': 0, 'reliability': 0.5,
               'reliability_low': 0.1, 'reliability_high': 0.9, 'sample_sufficient': False, 'unique_offered': 5,
               'unique_admitted': 0, 'notes': ['измерений не дали вывода']}
        answer = {
            'rows': [{**row, 'source_id': 'cur-41', 'status': 'measured', 'family_id': 'a'},
                     {**row, 'source_id': 'cur-43', 'status': 'no_data', 'family_id': 'a', 'measured': 0},
                     {**row, 'source_id': 'new-043', 'status': 'not_collected', 'family_id': 'b', 'measured': 0}],
            'warnings': ['наблюдений нет'], 'overlaps': [{'left': 'cur-41', 'right': 'cur-43', 'shared': 5, 'jaccard': 1,
                                                          'left_only': 0, 'right_only': 0, 'identical': True}],
            'families': [{'family_id': 'a', 'members': ['cur-41', 'cur-43'], 'endpoints': 5, 'unique_endpoints': 5,
                          'identical_group': True}],
            'cost': [{'admitted': 0, 'seconds': None, 'bytes': None, 'attempts': None, 'reason': 'нет адреса'}] * 3,
            'biases': [{'code': code, 'detail': 'выборка меньше', 'sources': ['cur-41']} for code in desk.BIAS_CODES],
            'suppliers': {'equal_terms': False, 'warnings': ['статусы источников различаются']},
        }
        self.page.route('**/api/sources/compare?*', lambda route: route.fulfill(json=answer))

        for lang in ('en', 'de', 'ar'):
            with self.subTest(lang=lang):
                self._open('results', lang=lang)
                expect(self.page.locator('html')).to_have_attribute('lang', lang)
                if lang == 'ar':
                    expect(self.page.locator('html')).to_have_attribute('dir', 'rtl')

                with self.page.expect_response(lambda r: '/api/export-program?format=squid' in r.url and r.status == 200):
                    self.page.locator('#program-export-select').select_option('squid')
                expect(self.page.locator('#program-export-note')).to_be_visible()

                for selector in ('#program-export', '#program-export-note'):
                    text = self.page.locator(selector).inner_text()
                    self.assertIsNone(CYRILLIC_RE.search(text), f'Cyrillic leaked in {selector} for {lang}: {text!r}')

                self.page.goto(f'{self.url}#sources')
                self.page.locator('#page-sources').wait_for(state='visible')
                expect(self.page.locator('#source-compare-card')).to_be_visible()
                expect(self.page.locator('#catalog-abandoned-bar')).to_be_visible()
                self.page.locator('#source-compare-input').fill('cur-41, cur-43')
                self.page.locator('#source-compare-run').click()
                expect(self.page.locator('#source-compare-detail li')).to_have_count(3 + len(desk.BIAS_CODES))
                for selector in ('#source-compare-card', '#catalog-abandoned-bar'):
                    text = self.page.locator(selector).inner_text()
                    self.assertIsNone(CYRILLIC_RE.search(text), f'Cyrillic leaked in {selector} for {lang}: {text!r}')

                self.page.goto(f'{self.url}#scan')
                self.page.locator('#page-scan').wait_for(state='visible')
                expect(self.page.locator('html')).to_have_attribute('lang', lang)


if __name__ == '__main__':
    unittest.main()
