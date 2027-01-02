# SPDX-License-Identifier: GPL-3.0-only
"""Playwright checks for one-click country proxies (Idea 134): Desktop and website."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse

from proxy_workbench.workspace.yaml import loads_own_texts
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / 'docs'


def _country_payload(rows: list[dict], country: str) -> dict:
    return {
        'profile': 'demo',
        'request_profile': 'workbench',
        'snapshot_state': 'ready',
        'published': True,
        'scope_digest': 'digest-country-jump',
        'offset': 0,
        'total': len(rows),
        'rows': rows,
        'targets': [{'name': 'Example', 'url': 'https://example.org/'}],
        'counts': {
            'fresh': len(rows),
            'stale': 0,
            'failed': 0,
            'unknown': 0,
            'rejected': 0,
            'all': len(rows),
        },
        'filter_stats': {
            'in_scope': 1,
            'hidden': {'country': 1 if not rows and country else 0},
            'rejected': {},
        },
        'regions': [{'country': 'NL', 'total': 1, 'fresh': 1, 'stale': 0, 'failed': 0, 'unknown': 0, 'rejected': 0}],
    }


def _site_html(i18n: dict) -> str:
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Proxies by country</title>
  <link rel="stylesheet" href="/proxies-country.css">
</head>
<body>
  <main class="pxcountry site-wrap" data-lang="en">
    <header class="opening">
      <h1>{i18n['heading']}</h1>
      <p id="pxc-status" class="pxc-status" role="status" aria-live="polite" data-updated="{i18n['updated']}" data-error="{i18n['error']}">{i18n['loading']}</p>
      <span id="pxc-announce" role="status" aria-live="polite"></span>
    </header>
    <section id="pxc-controls" class="plate pxc-controls-wrap" hidden>
      <div class="pxc-controls">
        <label class="pxc-search-wrap">
          <input type="search" class="slot" id="pxc-search" autocomplete="off">
        </label>
        <button type="button" class="station" id="pxc-all-btn" hidden>{i18n['all_countries']}</button>
      </div>
    </section>
    <section id="pxc-detail" class="pxc-detail" hidden>
      <h2 id="pxc-country-title" class="pxc-country-title"></h2>
      <div class="pxc-pair">
        <article class="plate pxc-panel"><h3 id="pxc-vpn-h">{i18n['vpn_heading']}</h3><div id="pxc-vpn-body"></div></article>
        <article class="plate pxc-panel"><h3 id="pxc-prx-h">{i18n['proxies_heading']}</h3><div id="pxc-prx-body"></div></article>
      </div>
    </section>
    <section id="pxc-grid-wrap" class="pxc-grid-wrap" hidden>
      <div id="pxc-grid" class="pxc-grid"></div>
      <p id="pxc-empty" class="small pxc-empty" hidden>{i18n['empty_countries']}</p>
    </section>
  </main>
  <script id="proxies-country-i18n" type="application/json">{json.dumps(i18n)}</script>
  <script src="/proxies-country.js"></script>
</body>
</html>
"""


class CountryProxyJumpTests(unittest.TestCase):
    def setUp(self):
        try:
            from playwright.sync_api import expect, sync_playwright
        except ImportError as exc:
            self.skipTest(f'playwright is required: {exc}')
        from proxy_workbench.desktop.updates import version_notice
        from proxy_workbench.web.panels import OwnerPanelsMixin
        from tests.support import web_support as ws
        from tests.unblock.servers import test_unblock_ui as ub_base

        self.expect = expect
        self.ub_base = ub_base
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        self.enterContext(mock.patch.object(version_notice.VersionNotice, 'start'))
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.server = ws.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.starts: list[dict] = []
        self.results_queries: list[dict] = []
        self.snapshot_state = 'ready'
        self.force_empty_results = False
        self.force_counts_all = None
        self.only_old = False
        self.held = None                # A list keeps the answer with the settings back.
        self.stub = ub_base.Stub()
        self.stub.state['capabilities'] = dict(device=True)
        self.stub.state['options'] = dict(
            allow_public=True, hide_address=False, kill_switch=False,
            device=False, system_proxy=True, mode='all', country='',
        )
        self.stub.state['auto'] = dict(
            asked=True, running=False, steps=[], code=None,
            network=None, installing=False, address_open=False,
        )
        self.stub.state['truth'] = dict(calls=None, address=None, other_vpn=False, partly=False, sealed=False)
        self.stub.state['session'] = dict(
            running=False, phase='idle', mode='all', strategy='auto', code=None, reason=None, way=None,
            sites='direct', address_hidden=False, checks=[], device=False, domains=[], direct_domains=[],
            port=None, system_proxy=False, system_proxy_wanted=False, system_proxy_holder=None,
            kill_switch=False, up=0, down=0, since=None, stopping=False, selected=None, current=None,
        )
        self.stub.replies['countries'] = lambda _body: dict(
            ok=True,
            order='speed',
            reading=False,
            due=False,
            read_at=1790000000,
            read_asks=False,
            unnamed=0,
            banned=0,
            countries=[
                dict(country='NL', count=12, working=3, own=0, latency_ms=90),
                dict(country='JP', count=5, working=0, own=0, latency_ms=None),
            ],
            usual=[],
        )
        self.stub.replies['countries.servers'] = lambda body: dict(
            ok=True,
            country=body.get('country', ''),
            known=5,
            left=0,
            can_more=False,
            banned=0,
            servers=[],
        )
        self.browser = self.enterContext(sync_playwright()).chromium.launch(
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
        self.addCleanup(self.browser.close)

    def _route_desktop(self, route):
        request = route.request
        url = request.url
        if not url.startswith(self.url):
            return route.abort()
        parsed = urlparse(url)
        if parsed.path == '/api/unblock':
            return route.fulfill(json=self.stub.handle(request.post_data_json))
        if parsed.path == '/api/settings' and self.held is not None:
            return self.held.append(route)
        if parsed.path == '/api/results':
            qs = parse_qs(parsed.query)
            country = (qs.get('country') or [''])[0].strip().upper()
            q = (qs.get('q') or [''])[0].strip()
            collection = (qs.get('collection') or [''])[0].strip()
            self.results_queries.append({'country': country, 'q': q, 'collection': collection})
            if self.snapshot_state == 'broken':
                payload = _country_payload([], country)
                payload['snapshot_state'] = 'broken'
                return route.fulfill(json=payload)
            if country == 'NL' and not q and not collection and not self.force_empty_results:
                row = dict(
                    proxy='http://198.51.100.10:8080',
                    protocol='http',
                    country='NL',
                    score=88.0,
                    latency_ms=110,
                    jitter_ms=12,
                    min_target_reliability=1.0,
                    freshness='fresh',
                    anonymity=dict(level='elite'),
                    reputation=dict(status='clean'),
                    detail_token='tok-nl-1',
                    history=[dict(ok=True)],
                )
                return route.fulfill(json=_country_payload([row], country))
            payload = _country_payload([], country)
            if self.force_counts_all is not None:
                payload['counts']['all'] = self.force_counts_all
                payload['counts']['fresh'] = self.force_counts_all
            if self.only_old:
                payload['counts'].update(all=3, stale=3)
            return route.fulfill(json=payload)
        if parsed.path == '/api/start':
            body = request.post_data_json or {}
            self.starts.append(body)
            return route.fulfill(json={'id': 'job-country-1', 'ok': True})
        return route.continue_()

    def _new_desktop_page(self, *, advanced: bool = False, viewport: dict | None = None):
        context = self.browser.new_context(
            locale='en-US',
            service_workers='block',
            viewport=viewport or {'width': 1440, 'height': 900},
        )
        self.addCleanup(context.close)
        context.route('**/*', self._route_desktop)
        page = context.new_page()
        page.set_default_timeout(10000)
        errors: list[str] = []
        page.on('pageerror', lambda err: errors.append(str(err)))
        self.addCleanup(self.assertEqual, errors, [])
        mode_js = "localStorage.setItem('proxy-workbench-advanced-v1', 'yes');" if advanced else "localStorage.setItem('proxy-workbench-advanced-v1', 'no');"
        page.add_init_script(f"""
            localStorage.setItem('proxy-workbench-lang', 'en');
            localStorage.setItem('proxy-workbench-theme', 'dark');
            localStorage.setItem('proxy-workbench-start-guide-v1', '1');
            {mode_js}
        """)
        return page

    def _open_countries(self, page):
        page.goto(self.url + '#unblock')
        page.wait_for_function("() => document.querySelector('#ob-hero')?.dataset.phase !== 'loading'", timeout=8000)
        page.locator('#ob-tile-country').click()
        self.expect(page.locator('#ob-countries')).to_be_visible()
        self.expect(page.locator('.ob-country-proxies[data-country-proxies="NL"]')).to_be_visible()

    def test_simple_mode_country_with_proxies_opens_filtered_list_without_starting(self):
        page = self._new_desktop_page(advanced=False)
        self._open_countries(page)
        page.locator('.ob-country-proxies[data-country-proxies="NL"]').click()
        self.expect(page.locator('#page-results.active')).to_be_visible()
        self.assertEqual(page.locator('#result-country').input_value(), 'NL')
        self.expect(page.locator('#shell-list')).to_contain_text('198.51.100.10:8080')
        self.assertEqual(self.starts, [])

    def test_simple_mode_empty_country_offers_search_and_starts_only_on_click(self):
        page = self._new_desktop_page(advanced=False)
        self._open_countries(page)
        jp_row = page.locator('.ob-country-row', has=page.locator('[data-country-proxies="JP"]'))
        jp_row.locator('.ob-country-open').click()
        self.expect(page.locator('#ob-country')).to_be_visible()
        sheet_btn = page.locator('#ob-country-actions [data-country-proxies="JP"]')
        self.expect(sheet_btn).to_contain_text('Proxies of this country')
        sheet_btn.click()

        self.expect(page.locator('#page-results.active')).to_be_visible()
        self.assertEqual(page.locator('#result-country').input_value(), 'JP')
        offer = page.locator('#shell-list .shell-state-slot')
        self.expect(offer).to_contain_text('No proxies yet (Japan)')
        start_btn = offer.get_by_role('button', name='Start search (Japan)')
        self.expect(start_btn).to_be_visible()
        self.assertEqual(self.starts, [])

        start_btn.click()
        self.expect(page.locator('#page-scan.active')).to_be_visible()
        self.assertEqual(page.locator('#quick-countries').input_value(), 'JP')
        self.assertEqual(page.locator('#shell-country-select').input_value(), 'JP')
        page.wait_for_timeout(200)
        self.assertEqual(len(self.starts), 1)
        self.assertEqual(self.starts[0]['settings']['countries'], 'JP')

    def test_advanced_mode_empty_country_offers_search_button(self):
        page = self._new_desktop_page(advanced=True)
        self._open_countries(page)
        page.locator('.ob-country-proxies[data-country-proxies="JP"]').click()
        self.expect(page.locator('#page-results.active')).to_be_visible()
        self.assertEqual(page.locator('#result-country').input_value(), 'JP')
        offer_btn = page.locator('#result-filter-help [data-result-filter="search_country"]')
        self.expect(offer_btn).to_be_visible()
        self.expect(offer_btn).to_contain_text('Start search (Japan)')
        self.assertEqual(self.starts, [])

        offer_btn.click()
        self.expect(page.locator('#page-scan.active')).to_be_visible()
        self.assertEqual(page.locator('#countries').input_value(), 'JP')
        page.wait_for_timeout(200)
        self.assertEqual(len(self.starts), 1)
        self.assertEqual(self.starts[0]['settings']['countries'], 'JP')

    def test_narrow_viewport_with_saved_advanced_mode_starts_country_search(self):
        page = self._new_desktop_page(advanced=True, viewport={'width': 390, 'height': 844})
        self._open_countries(page)
        page.locator('.ob-country-proxies[data-country-proxies="JP"]').click()
        self.expect(page.locator('#page-results.active')).to_be_visible()
        offer = page.locator('#shell-list .shell-state-slot')
        start_btn = offer.get_by_role('button', name='Start search (Japan)')
        self.expect(start_btn).to_be_visible()
        start_btn.click()
        self.expect(page.locator('#page-scan.active')).to_be_visible()
        self.assertEqual(page.locator('#quick-countries').input_value(), 'JP')
        page.wait_for_timeout(200)
        self.assertEqual(len(self.starts), 1)
        self.assertEqual(self.starts[0]['settings']['countries'], 'JP')

    def test_open_proxies_for_country_clears_stale_collection_filter(self):
        page = self._new_desktop_page(advanced=False)
        self._open_countries(page)
        page.evaluate("""() => {
            const sel = document.getElementById('result-collection');
            const opt = new Option('Old collection', 'old-col');
            sel.add(opt);
            sel.value = 'old-col';
        }""")
        page.locator('.ob-country-proxies[data-country-proxies="NL"]').click()
        self.expect(page.locator('#page-results.active')).to_be_visible()
        self.assertEqual(page.locator('#result-collection').input_value(), '')
        self.expect(page.locator('#shell-list')).to_contain_text('198.51.100.10:8080')
        self.assertTrue(any(q['country'] == 'NL' and q['collection'] == '' for q in self.results_queries))

    def test_simple_mode_country_with_extra_search_shows_no_match_not_empty_country(self):
        page = self._new_desktop_page(advanced=False)
        self.force_counts_all = 1
        self._open_countries(page)
        page.evaluate("""() => {
            window.openProxiesForCountry('NL');
        }""")
        self.expect(page.locator('#page-results.active')).to_be_visible()
        page.evaluate("""() => {
            document.getElementById('result-search').value = 'no-such-proxy';
            loadResults();
        }""")
        offer = page.locator('#shell-list .shell-state-slot')
        self.expect(offer).not_to_contain_text('No proxies yet (Netherlands)')
        self.expect(offer.get_by_role('button', name='Start search (Netherlands)')).to_have_count(0)
        self.expect(offer.get_by_role('button', name='Show all again')).to_be_visible()

    def test_simple_mode_offers_the_search_where_a_country_has_only_old_results(self):
        page = self._new_desktop_page(advanced=False)
        self.only_old = True
        self._open_countries(page)
        page.locator('.ob-country-proxies[data-country-proxies="JP"]').click()
        offer = page.locator('#shell-list .shell-state-slot')
        self.expect(offer.get_by_role('button', name='Start search (Japan)')).to_be_visible()

    def test_settings_that_come_late_leave_the_chosen_country(self):
        page = self._new_desktop_page(advanced=False)
        self.held = []
        self._open_countries(page)
        page.locator('.ob-country-proxies[data-country-proxies="NL"]').click()
        self.expect(page.locator('#page-results.active')).to_be_visible()
        self.assertTrue(self.held)
        held, self.held = self.held, None
        for route in held:
            route.continue_()
        page.wait_for_function('() => savedSettingsForm !== null')
        self.assertEqual(page.locator('#result-country').input_value(), 'NL')
        self.expect(page.locator('#result-country-chips .country-chip')).to_have_count(1)
        self.expect(page.locator('#shell-list')).to_contain_text('198.51.100.10:8080')

    def test_broken_snapshot_does_not_offer_country_search(self):
        page = self._new_desktop_page(advanced=False)
        self.snapshot_state = 'broken'
        self._open_countries(page)
        page.locator('.ob-country-proxies[data-country-proxies="JP"]').click()
        self.expect(page.locator('#page-results.active')).to_be_visible()
        offer = page.locator('#shell-list .shell-state-slot')
        self.expect(offer).not_to_contain_text('No proxies yet (Japan)')
        self.expect(offer.get_by_role('button', name='Start search (Japan)')).to_have_count(0)

    def test_invalid_placeholder_country_has_no_proxies_button(self):
        self.stub.replies['countries'] = lambda _body: dict(
            ok=True,
            order='speed',
            reading=False,
            due=False,
            read_at=1790000000,
            read_asks=False,
            unnamed=0,
            banned=0,
            countries=[
                dict(country='NL', count=12, working=3, own=0, latency_ms=90),
                dict(country='XX', count=2, working=1, own=0, latency_ms=120),
            ],
            usual=[],
        )
        page = self._new_desktop_page(advanced=False)
        self._open_countries(page)
        self.expect(page.locator('.ob-country-proxies[data-country-proxies="NL"]')).to_have_count(1)
        self.expect(page.locator('.ob-country-proxies[data-country-proxies="XX"]')).to_have_count(0)
        xx_row = page.locator('.ob-country-row', has=page.locator('.ob-country-open[aria-label*="XX"]'))
        self.expect(xx_row).to_have_count(1)
        xx_row.locator('.ob-country-open').click()
        self.expect(page.locator('#ob-country')).to_be_visible()
        self.expect(page.locator('#ob-country-actions [data-country-proxies="XX"]')).to_have_count(0)

    def test_website_proxies_country_card_copies_ready_addresses(self):
        i18n = loads_own_texts((DOCS / '_data' / 'proxies_country.yml').read_bytes())['en']
        site_html = _site_html(i18n)
        site_css = (DOCS / 'proxies-country.css').read_text(encoding='utf-8')
        site_js = (DOCS / 'proxies-country.js').read_text(encoding='utf-8')
        fresh = {
            'checked_at': '2026-12-29T12:00:00Z',
            'countries': {'DE': 5, 'AE': 1, 'IS': 2},
            'best_ms': {'DE': 40, 'AE': 90, 'IS': 95},
        }
        countries = {
            'schema': 1,
            'checked_at': '2026-12-29T12:00:00Z',
            'countries': {
                'DE': [
                    {'kind': 'http', 'address': '45.10.1.1:8080', 'ms': 120},
                    {'kind': 'socks5', 'address': '45.10.1.2:1080', 'ms': 80},
                ],
                'AE': [
                    {'kind': 'http', 'address': '45.20.1.1:8080', 'ms': 90},
                ],
            },
        }

        context = self.browser.new_context(
            locale='en-US',
            service_workers='block',
            viewport={'width': 1280, 'height': 800},
        )
        self.addCleanup(context.close)

        def route_site(route):
            url = route.request.url
            if url == 'http://127.0.0.1/proxies-country.html':
                return route.fulfill(content_type='text/html; charset=utf-8', body=site_html)
            if url == 'http://127.0.0.1/proxies-country.css':
                return route.fulfill(content_type='text/css; charset=utf-8', body=site_css)
            if url == 'http://127.0.0.1/proxies-country.js':
                return route.fulfill(content_type='application/javascript; charset=utf-8', body=site_js)
            if url.endswith('/fresh.json'):
                return route.fulfill(json=fresh)
            if url.endswith('/proxies/countries.json'):
                return route.fulfill(json=countries)
            return route.abort()

        context.route('**/*', route_site)
        page = context.new_page()
        page.set_default_timeout(10000)
        page.add_init_script("""
            window.__copiedText = null;
            Object.defineProperty(navigator, 'clipboard', {
              configurable: true,
              value: {
                writeText: async text => { window.__copiedText = text; },
              },
            });
        """)
        page.goto('http://127.0.0.1/proxies-country.html')
        de_copy = page.locator('.pxc-card-copy[data-copy-proxies="DE"]')
        self.expect(de_copy).to_be_visible()
        self.expect(de_copy).to_have_text(i18n['country_proxies_copy'])
        self.expect(page.locator('.pxc-card-copy[data-copy-proxies="IS"]')).to_have_count(0)

        de_copy.click()
        self.assertEqual(
            page.evaluate('() => window.__copiedText'),
            'socks5://45.10.1.2:1080\nhttp://45.10.1.1:8080',
        )
        self.expect(de_copy).to_have_text(i18n['copied'])
        self.expect(page.locator('#pxc-detail')).to_be_hidden()

        page.locator('.pxc-card-open[data-code="DE"]').click()
        self.expect(page.locator('#pxc-detail')).to_be_visible()
        self.expect(page.locator('#pxc-country-title')).to_contain_text('DE')

        page.locator('#pxc-all-btn').click()
        page.locator('.pxc-card-open[data-code="AE"]').click()
        self.expect(page.locator('#pxc-country-title')).to_contain_text('AE')
        page.locator('.pxc-filters button', has_text=i18n['filter_socks5']).click()
        page.evaluate("() => { window.__copiedText = 'KEEP_ME'; }")
        copy_all = page.locator('#pxc-prx-body .pxc-actions .pxc-copy-btn').nth(1)
        self.expect(copy_all).to_have_text(i18n['proxies_copy_all'])
        copy_all.click()
        self.expect(page.locator('#pxc-announce')).to_have_text(i18n['copy_failed'])
        self.assertEqual(page.evaluate('() => window.__copiedText'), 'KEEP_ME')
        self.expect(copy_all).to_have_text(i18n['copy_failed'])


if __name__ == '__main__':
    unittest.main()
