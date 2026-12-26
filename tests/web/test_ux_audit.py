"""UX audit regression checks: static invariants and offline Chrome visual checks."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / 'proxy_workbench' / 'ui'
FRONTEND = ROOT / 'frontend'


class UxAuditStaticTests(unittest.TestCase):
    def test_frontend_bundle_is_up_to_date(self):
        res = subprocess.run([sys.executable, str(FRONTEND / 'build.py'), '--check'],
                             capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_ux_audit_assets_are_bundled(self):
        css = (UI / 'style.css').read_text(encoding='utf-8')
        js = (UI / 'app.js').read_text(encoding='utf-8')
        self.assertIn('#first-run .first-run-card small', css)
        self.assertIn('#first-run:not([hidden])', css)
        self.assertIn('#shell-menu #shell-preferences footer', css)
        self.assertIn('setupBootstrapNoticeTranslation', js)
        self.assertIn('setupCountryEmptyNotice', js)
        self.assertIn('ob-country-lists', js)
        self.assertIn('ob-country-find', js)

    def test_locale_typo_and_new_key(self):
        ru = (FRONTEND / 'app' / 'ru.mjs').read_text(encoding='utf-8')
        en = (FRONTEND / 'app' / 'en.mjs').read_text(encoding='utf-8')
        self.assertNotIn('уходитDIRECT', ru)
        self.assertIn('уходит в DIRECT', ru)
        self.assertIn("'uxaudit.keysBootstrapNotice':", en)
        self.assertIn("'uxaudit.keysBootstrapNotice':", ru)

    def test_gateway_offline_is_not_hardcoded_english(self):
        src = (FRONTEND / 'app' / 'gateway-and-workspace.js').read_text(encoding='utf-8')
        self.assertNotIn("'rotating proxy is off'", src)
        self.assertIn("t('gateway.offline')", src)

    def test_results_unfiltered_empty_state_uses_empty_desc(self):
        src = (FRONTEND / 'app' / 'narrow.js').read_text(encoding='utf-8')
        self.assertIn("filtered ? (errText || t('shell.emptyDesc')) : t('shell.emptyDesc')", src)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class UxAuditBrowserTests(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        from proxy_workbench.desktop.updates import version_notice
        from proxy_workbench.web.panels import OwnerPanelsMixin
        from tests.support import web_support as ws
        from tests.unblock.servers import test_unblock_ui as ub_base

        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        self.enterContext(mock.patch.object(version_notice.VersionNotice, 'start'))
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.server = ws.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.stub = ub_base.Stub()
        self.stub.state['nodes'] = []
        self.stub.state['capabilities'] = dict(device=True)
        self.stub.state['countries'] = []
        self.stub.state['options'] = dict(allow_public=False, hide_address=False, kill_switch=False,
                                          device=False, system_proxy=True, mode='all', country='')
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None,
                                       network=None, installing=False, address_open=False)
        self.stub.state['truth'] = dict(calls=None, address=None, other_vpn=False, partly=False, sealed=False)
        self.stub.state['session'] = dict(
            running=False, phase='idle', mode='all', strategy='auto', code=None, reason=None, way=None,
            sites='direct', address_hidden=False, checks=[], device=False, domains=[], direct_domains=[],
            port=None, system_proxy=False, system_proxy_wanted=False, system_proxy_holder=None,
            kill_switch=False, up=0, down=0, since=None, stopping=False, selected=None, current=None)
        self.ub_base = ub_base
        self.browser = self.enterContext(sync_playwright()).chromium.launch(
            channel='chrome', headless=True, args=[
                '--disable-background-networking', '--disable-sync', '--disable-component-update',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(self.browser.close)

    def _new_page(self, lang, theme, vw, vh, advanced=False):
        context = self.browser.new_context(
            locale={'ru': 'ru-RU', 'en': 'en-US', 'de': 'de-DE'}[lang],
            service_workers='block',
            viewport={'width': vw, 'height': vh},
        )
        self.addCleanup(context.close)
        holder = self
        context.route('**/*', lambda route: self.ub_base.Desktop.route(holder, route))
        page = context.new_page()
        page.set_default_timeout(10000)
        adv_js = "localStorage.setItem('proxy-workbench-advanced-v1', 'yes');" if advanced else ''
        page.add_init_script(f"""
            localStorage.setItem('proxy-workbench-theme', '{theme}');
            localStorage.setItem('proxy-workbench-lang', '{lang}');
            {adv_js}
            window.__pwCls = 0;
            try {{
              new PerformanceObserver(list => {{
                for (const e of list.getEntries()) {{
                  if (!e.hadRecentInput) window.__pwCls += e.value;
                }}
              }}).observe({{type: 'layout-shift', buffered: true}});
            }} catch {{}}
        """)
        return page

    def test_first_run_cards_and_cls(self):
        for lang in ('ru', 'de'):
            for vw, vh in ((1440, 900), (390, 844)):
                with self.subTest(lang=lang, vw=vw):
                    page = self._new_page(lang, 'dark', vw, vh)
                    page.goto(self.url)
                    page.wait_for_selector('#first-run:not([hidden])')
                    if lang == 'de':
                        page.wait_for_function("() => document.documentElement.lang === 'de'", timeout=5000)
                    page.wait_for_timeout(200)
                    cls = page.evaluate('() => window.__pwCls || 0')
                    self.assertLessEqual(cls, 0.05, f'CLS {cls} too high')
                    widths = page.evaluate("""() =>
                        [...document.querySelectorAll('#first-run .first-run-card b')]
                        .map(el => el.getBoundingClientRect().width)""")
                    self.assertEqual(len(widths), 2)
                    for w in widths:
                        self.assertGreaterEqual(w, 150, f'narrow card title width {w}')

    def test_simple_empty_results_quick_url_gateway_and_sheet(self):
        for lang, expected_desc in (
            ('ru', 'Запустите проверку, чтобы найти рабочие адреса.'),
            ('en', 'Run a check to find working addresses.'),
        ):
            with self.subTest(lang=lang):
                page = self._new_page(lang, 'light', 390, 844)
                page.goto(self.url)
                page.wait_for_selector('#first-run:not([hidden])')
                page.locator('#first-run-unblock').click()
                page.wait_for_selector('#page-unblock.active')
                page.wait_for_function("() => document.querySelector('#ob-hero')?.dataset.phase !== 'loading'", timeout=8000)

                page.evaluate("() => showTab('results')")
                page.wait_for_selector('#page-results.active')
                page.wait_for_selector('#shell-list .shell-state-slot')
                self.assertIn(expected_desc, page.locator('#shell-list').inner_text())

                page.evaluate("() => showTab('scan')")
                page.wait_for_selector('#page-scan.active')
                trunc = page.evaluate("""() => {
                    const inp = document.getElementById('quick-url');
                    const cs = getComputedStyle(inp);
                    const ctx = document.createElement('canvas').getContext('2d');
                    ctx.font = `${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;
                    const textW = ctx.measureText(inp.placeholder).width;
                    const availW = inp.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
                    return {textW, availW, placeholder: inp.placeholder};
                }""")
                self.assertLessEqual(trunc['textW'], trunc['availW'] + 2, f'truncated placeholder: {trunc}')

                page.evaluate("() => showTab('unblock')")
                page.wait_for_selector('#page-unblock.active')
                page.locator('#shell-gear').click()
                page.wait_for_selector('#shell-menu[open]')
                footer_disp = page.evaluate("() => { const f = document.querySelector('#shell-menu #shell-preferences footer'); return f ? getComputedStyle(f).display : 'none'; }")
                self.assertEqual(footer_disp, 'none')
                colors = page.evaluate("""() => {
                    const dlg = document.getElementById('shell-menu');
                    const head = dlg.querySelector('.shell-sheet-head');
                    return {dlgBg: getComputedStyle(dlg).backgroundColor, headBg: getComputedStyle(head).backgroundColor};
                }""")
                self.assertEqual(colors['dlgBg'], colors['headBg'])
                page.keyboard.press('Escape')

        page = self._new_page('de', 'dark', 390, 844)
        page.goto(self.url)
        page.wait_for_selector('#first-run:not([hidden])')
        page.wait_for_function("() => document.documentElement.lang === 'de'", timeout=5000)
        page.locator('#first-run-unblock').click()
        page.wait_for_selector('#page-unblock.active')
        page.evaluate("() => showTab('gateway')")
        page.wait_for_selector('#page-gateway.active')
        page.wait_for_timeout(150)
        overflow = page.evaluate('() => document.documentElement.scrollWidth - document.documentElement.clientWidth')
        self.assertLessEqual(overflow, 0)
        h = page.evaluate("() => document.getElementById('shell-gateway-state')?.getBoundingClientRect().height || 0")
        self.assertLessEqual(h, 34, f'gateway state wrapped: {h}px')

    def test_countries_drawer_hides_redundant_empty_hint(self):
        page = self._new_page('ru', 'dark', 1440, 900)
        page.goto(self.url)
        page.wait_for_selector('#first-run:not([hidden])')
        page.locator('#first-run-unblock').click()
        page.wait_for_selector('#page-unblock.active')
        page.wait_for_function("() => document.querySelector('#ob-hero')?.dataset.phase !== 'loading'", timeout=8000)
        page.locator('#ob-tile-country').click()
        page.wait_for_selector('#ob-panel[open]')
        page.wait_for_timeout(150)
        visible_empty = page.evaluate("""() =>
            [...document.querySelectorAll('#ob-country-lists p.hint')]
            .some(p => !p.hidden && p.textContent.trim() === 'С таким названием ничего нет.')""")
        self.assertFalse(visible_empty, 'redundant empty-search message shown with empty query')

        page.locator('#ob-country-find').fill('zzzzzz')
        page.wait_for_timeout(150)
        visible_empty_after = page.evaluate("""() =>
            [...document.querySelectorAll('#ob-country-lists p.hint')]
            .some(p => !p.hidden && p.textContent.trim() === 'С таким названием ничего нет.')""")
        self.assertTrue(visible_empty_after, 'empty-search message should appear for non-matching query')

    def test_advanced_gateway_contrast_de_label_and_keys_notice(self):
        page_de = self._new_page('de', 'light', 1024, 768, advanced=True)
        page_de.goto(self.url)
        page_de.wait_for_selector('#page-scan.active, #page-unblock.active, #first-run:not([hidden])')
        if page_de.locator('#first-run').is_visible():
            page_de.locator('#first-run-scan').click()
        page_de.wait_for_function("() => document.documentElement.lang === 'de'", timeout=5000)
        page_de.evaluate("() => showTab('gateway')")
        page_de.wait_for_selector('#page-gateway.active')
        page_de.wait_for_timeout(150)
        pool_text = page_de.locator('#connect-pool').inner_text().strip()
        self.assertNotIn('rotating proxy is off', pool_text.lower())
        ratio = page_de.evaluate(r"""() => {
            const el = document.querySelector('#copy-gateway-hero .btn-text') || document.getElementById('copy-gateway-hero');
            const parse = s => {
                const m = s.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)/);
                return m ? [+m[1], +m[2], +m[3], m[4] === undefined ? 1 : +m[4]] : [0,0,0,0];
            };
            const blend = (f, b) => [f[0]*f[3]+b[0]*(1-f[3]), f[1]*f[3]+b[1]*(1-f[3]), f[2]*f[3]+b[2]*(1-f[3]), 1];
            const lum = c => {
                const v = c.slice(0,3).map(x => { x /= 255; return x <= 0.03928 ? x/12.92 : Math.pow((x+0.055)/1.055, 2.4); });
                return 0.2126*v[0] + 0.7152*v[1] + 0.0722*v[2];
            };
            let bg = [244,247,248,1];
            const chain = [];
            let cur = el;
            while (cur) { const c = parse(getComputedStyle(cur).backgroundColor); if (c[3] > 0) chain.push(c); cur = cur.parentElement; }
            for (let i = chain.length - 1; i >= 0; i--) bg = blend(chain[i], bg);
            const fg = blend(parse(getComputedStyle(el).color), bg);
            const l1 = lum(fg), l2 = lum(bg);
            return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
        }""")
        self.assertGreaterEqual(ratio, 4.5, f'low contrast on #copy-gateway-hero: {ratio}')

        page_ru = self._new_page('ru', 'dark', 1440, 900, advanced=True)
        page_ru.goto(self.url)
        page_ru.wait_for_selector('#page-scan.active, #page-unblock.active, #first-run:not([hidden])')
        if page_ru.locator('#first-run').is_visible():
            page_ru.locator('#first-run-scan').click()
        page_ru.evaluate("() => showTab('keys')")
        page_ru.wait_for_selector('#page-keys.active')
        end = time.monotonic() + 5
        while time.monotonic() < end:
            txt = page_ru.locator('#keys-bootstrap-note').inner_text().strip()
            if 'Административного ключа пока нет' in txt:
                break
            page_ru.wait_for_timeout(100)
        self.assertIn('Административного ключа пока нет', page_ru.locator('#keys-bootstrap-note').inner_text())
