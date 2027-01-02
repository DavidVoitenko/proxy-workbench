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
from proxy_workbench.proxies.sources import abandoned
from tests.support import web_support as ws, workbench_support as fixtures
from tests.support.offline_guard import offline_network

CYRILLIC_RE = re.compile(r'[\u0400-\u04FF]')


def _seed_export(home: Path, *, open_network: dict | None = None) -> list[dict]:
    now = time.time()
    proxies = (
        ('http://192.0.2.10:8080', 'DE'),
        ('socks5://192.0.2.11:1080', 'NL'),
        ('socks4://192.0.2.12:4145', 'FR'),
    )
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

        # Normal network shows no open-network warning.
        warning = self.page.locator('#open-network-warning')
        if warning.count():
            expect(warning).to_be_hidden()

        # Squid skips socks5 and socks4.
        with self.page.expect_response(lambda r: '/api/export-program?format=squid' in r.url and r.status == 200):
            select.select_option('squid')
        note = self.page.locator('#program-export-note')
        expect(note).to_be_visible()
        expect(note).to_have_attribute('dir', 'auto')
        expect(note).to_contain_text('Included 1 of 3')
        expect(note).to_contain_text('Skipped 2')
        expect(note).to_contain_text('Unsupported protocol: 2')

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
        expect(note).to_contain_text('form only')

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
        warning = self.page.locator('#open-network-warning')
        expect(warning).to_be_visible()
        expect(warning).to_have_attribute('dir', 'auto')
        expect(warning).to_contain_text('3 of 3')
        expect(warning).to_contain_text('--prefilter 0')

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
        expect(bar.locator('[role="status"]')).to_have_attribute('dir', 'auto')
        expect(bar).to_contain_text('Enabled lists unchanged for 30+ days: 1.')
        expect(self.page.locator('#catalog-list')).to_contain_text('Has not changed for 45 days')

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

        for lang in ('en', 'de', 'ar'):
            with self.subTest(lang=lang):
                self._open('results', lang=lang)
                expect(self.page.locator('html')).to_have_attribute('lang', lang)
                if lang == 'ar':
                    expect(self.page.locator('html')).to_have_attribute('dir', 'rtl')

                with self.page.expect_response(lambda r: '/api/export-program?format=squid' in r.url and r.status == 200):
                    self.page.locator('#program-export-select').select_option('squid')
                expect(self.page.locator('#program-export-note')).to_be_visible()

                for selector in ('#program-export-wrap', '#program-export-note'):
                    text = self.page.locator(selector).inner_text()
                    self.assertIsNone(CYRILLIC_RE.search(text), f'Cyrillic leaked in {selector} for {lang}: {text!r}')

                self.page.goto(f'{self.url}#sources')
                self.page.locator('#page-sources').wait_for(state='visible')
                expect(self.page.locator('#source-compare-card')).to_be_visible()
                expect(self.page.locator('#catalog-abandoned-bar')).to_be_visible()
                for selector in ('#source-compare-card', '#catalog-abandoned-bar'):
                    text = self.page.locator(selector).inner_text()
                    self.assertIsNone(CYRILLIC_RE.search(text), f'Cyrillic leaked in {selector} for {lang}: {text!r}')

                self.page.goto(f'{self.url}#scan')
                self.page.locator('#page-scan').wait_for(state='visible')
                expect(self.page.locator('html')).to_have_attribute('lang', lang)


if __name__ == '__main__':
    unittest.main()
