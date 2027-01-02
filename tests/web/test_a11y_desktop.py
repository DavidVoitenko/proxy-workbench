"""Desktop UI accessibility checks: static invariants and offline Chrome keyboard flow."""
from __future__ import annotations

from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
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


class _SvgAndRefParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_sidebar_nav = False
        self.nav_depth = 0
        self.sidebar_unmarked_svgs = []
        self.elements = []
        self.by_id = {}

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        self.elements.append((tag, data))
        if 'id' in data:
            self.by_id[data['id']] = (tag, data)
        if tag == 'nav' and data.get('aria-label') == 'WORKSPACE':
            self.in_sidebar_nav = True
            self.nav_depth = 1
        elif self.in_sidebar_nav and tag == 'nav':
            self.nav_depth += 1
        if self.in_sidebar_nav and tag == 'svg':
            if data.get('aria-hidden') != 'true' and not data.get('aria-label') and not data.get('role'):
                self.sidebar_unmarked_svgs.append(data)

    def handle_endtag(self, tag):
        if self.in_sidebar_nav and tag == 'nav':
            self.nav_depth -= 1
            if self.nav_depth <= 0:
                self.in_sidebar_nav = False


class DesktopA11yStaticTests(unittest.TestCase):
    def test_frontend_bundle_is_up_to_date(self):
        res = subprocess.run([sys.executable, str(FRONTEND / 'build.py'), '--check'],
                             capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_skip_link_and_main_landmark(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        parser = _SvgAndRefParser()
        parser.feed(html)
        skip = parser.by_id.get('skip-to-main')
        self.assertIsNotNone(skip, 'missing #skip-to-main link')
        self.assertEqual(skip[0], 'a')
        self.assertEqual(skip[1].get('href'), '#main-content')
        self.assertEqual(skip[1].get('data-i18n'), 'a11y.skipToMain')
        main = parser.by_id.get('main-content')
        self.assertIsNotNone(main, 'missing #main-content landmark')
        self.assertEqual(main[0], 'main')
        self.assertEqual(main[1].get('tabindex'), '-1')
        self.assertEqual(parser.sidebar_unmarked_svgs, [], 'sidebar nav SVGs must be aria-hidden="true"')

    def test_ob_simple_and_repair_antivirus_references(self):
        html = (UI / 'index.html').read_text(encoding='utf-8')
        self.assertRegex(html, r'id="ob-simple"[^>]*data-i18n="workspace\.simpleView\.simple"[^>]*>[^<]*\w')
        parser = _SvgAndRefParser()
        parser.feed(html)
        av = parser.by_id.get('ob-repair-antivirus')
        self.assertIsNotNone(av)
        ref = av[1].get('aria-labelledby')
        self.assertEqual(ref, 'ob-repair-av-title')
        self.assertIn(ref, parser.by_id)

    def test_unmarked_decorative_svgs_removed_from_key_panels(self):
        for name in ('entry.html', 'gateway.html', 'narrow.html', 'results.html', 'scan.html', 'sources.html'):
            text = (FRONTEND / 'index' / name).read_text(encoding='utf-8')
            for match in re.finditer(r'<svg\b[^>]*>', text):
                tag = match.group(0)
                if 'aria-hidden="true"' not in tag and 'aria-label=' not in tag and 'role=' not in tag:
                    self.fail(f'unmarked svg in {name}: {tag}')

    def test_a11y_css_covers_skip_link_dialogs_forced_colors_and_reduced_motion(self):
        css = (UI / 'style.css').read_text(encoding='utf-8')
        self.assertIn('.pw-skip-link', css)
        self.assertIn('dialog[open] :focus-visible', css)
        self.assertIn('@media (forced-colors: active)', css)
        self.assertIn('Highlight', css)
        self.assertIn('.shell-sheet[open]', css)
        self.assertIn('scroll-behavior: auto !important;', css)

    def test_focus_ring_respects_forced_colors_and_escape_key(self):
        src = (FRONTEND / 'app' / 'kit-micro.js').read_text(encoding='utf-8')
        self.assertIn("'(forced-colors: active)'", src)
        self.assertIn("e.key === 'Escape'", src)

    def test_new_locale_key_present_in_en_and_ru(self):
        for name in ('en.mjs', 'ru.mjs'):
            text = (FRONTEND / 'app' / name).read_text(encoding='utf-8')
            self.assertIn("'a11y.skipToMain':", text)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class DesktopA11yBrowserTests(unittest.TestCase):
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
        self.stub.state['nodes'] = [dict(
            id='aaaaaaaaaaaaaaaa', name='Demo', kind='vless', source='personal', enabled=True, country='DE',
            last=dict(ok=True, latency_ms=80, code=None, at=1), subscription=None, group=None, checks=[])]
        self.stub.state['capabilities'] = dict(device=True)
        self.stub.state['countries'] = [
            dict(code='DE', count=5, latency_ms=50, best_ms=50, servers=5),
            dict(code='NL', count=3, latency_ms=70, best_ms=70, servers=3),
        ]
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

    def _until(self, page, arrow_fn, timeout=15):
        end = time.monotonic() + timeout
        while not page.evaluate(arrow_fn):
            self.assertLess(time.monotonic(), end, 'timed out waiting for UI condition')
            page.wait_for_timeout(100)

    def _check_ax_tree_named(self, page):
        # A busy machine may be looked at between the button and its words, so a name has five seconds to come.
        for _ in range(10):
            unnamed = self._unnamed(page)
            if not unnamed:
                return
            page.wait_for_timeout(500)
        self.fail(f'unnamed AX nodes: {unnamed}')

    def _unnamed(self, page):
        cdp = page.context.new_cdp_session(page)
        try:
            return self._nameless(cdp, cdp.send('Accessibility.getFullAXTree'))
        finally:
            cdp.detach()

    @staticmethod
    def _nameless(cdp, tree):
        unnamed = []
        roles = {'button', 'link', 'textbox', 'combobox', 'searchbox', 'checkbox', 'switch',
                 'tab', 'menuitem', 'dialog', 'alertdialog', 'listbox', 'option'}
        for node in tree.get('nodes', []):
            if node.get('ignored'):
                continue
            role = (node.get('role') or {}).get('value', '')
            name = ((node.get('name') or {}).get('value') or '').strip()
            if role in roles and not name:
                element = cdp.send('DOM.describeNode', {'backendNodeId': node['backendDOMNodeId']})['node']
                unnamed.append((role, element.get('attributes')))
        return unnamed

    def test_beginner_keyboard_flow_ax_zoom_and_reduced_motion(self):
        for theme in ('dark', 'light'):
            with self.subTest(theme=theme):
                context = self.browser.new_context(
                    locale='ru-RU', service_workers='block',
                    viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
                self.addCleanup(context.close)
                holder = self
                context.route('**/*', lambda route: self.ub_base.Desktop.route(holder, route))
                page = context.new_page()
                page.set_default_timeout(10000)
                errors = []
                page.on('pageerror', lambda err: errors.append(str(err)))
                page.add_init_script(
                    f"localStorage.setItem('proxy-workbench-theme', '{theme}');"
                    "localStorage.setItem('proxy-workbench-lang', 'ru');")
                page.goto(self.url)
                page.wait_for_selector('#first-run:not([hidden])')
                self._check_ax_tree_named(page)

                # The question covers the page, so Tab stays inside it. The link to the content below it is no way out.
                for _ in range(8):
                    page.keyboard.press('Tab')
                    self.assertTrue(page.evaluate("() => document.activeElement === document.body || Boolean(document.activeElement.closest('#first-run'))"))

                # First launch choice via keyboard -> Internet (unblock).
                page.locator('#first-run-unblock').press('Enter')
                page.wait_for_selector('#page-unblock.active')
                self._until(page, "() => document.querySelector('#ob-hero')?.dataset.phase !== 'loading'")
                self._check_ax_tree_named(page)

                # The name of the button says what a press does. "Light theme, pressed" would say the opposite.
                toggle = page.locator('#theme-toggle')
                name = toggle.get_attribute('aria-label')
                toggle.press('Enter')
                self._until(page, f"() => document.getElementById('theme-toggle').getAttribute('aria-label') !== {json.dumps(name)}")
                self.assertIsNone(toggle.get_attribute('aria-pressed'))
                toggle.press('Enter')
                self._until(page, f"() => document.getElementById('theme-toggle').getAttribute('aria-label') === {json.dumps(name)}")

                # The connect button is described by the state and the note, and its word alone says what a press does.
                self.assertEqual(page.locator('#ob-connect').get_attribute('aria-describedby'), 'ob-connect-about')
                self._until(page, "() => document.querySelector('#ob-connect-about').textContent.startsWith(document.querySelector('#ob-state').textContent.trim() + ' ')")
                self.assertIsNone(page.locator('#ob-connect').get_attribute('aria-pressed'))

                # Open country dialog via keyboard, Tab inside, Escape restores focus.
                page.locator('#ob-tile-country').press('Enter')
                page.wait_for_selector('#ob-panel[open]')
                page.keyboard.press('Tab')
                self.assertTrue(page.evaluate("() => Boolean(document.activeElement?.closest('#ob-panel'))"))
                page.keyboard.press('Escape')
                page.wait_for_selector('#ob-panel:not([open])', state='attached')
                self.assertEqual(page.evaluate('() => document.activeElement?.id'), 'ob-tile-country')

                # Simulated connected state (no real VPN started).
                self.stub.state['session'] = dict(
                    self.stub.state['session'], running=True, phase='connected', way='key',
                    sites='connection', address_hidden=True, system_proxy=True, system_proxy_wanted=True,
                    since=int(time.time()) - 30,
                    current=dict(id='aaaaaaaaaaaaaaaa', name='Demo', latency_ms=80,
                                 tool=None, source='personal', country='DE'))
                page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
                self._until(page, "() => document.querySelector('#ob-hero')?.dataset.phase === 'connected'")
                self.assertEqual(page.locator('#ob-connect-word').text_content(), 'Отключить')
                self.assertIsNone(page.locator('#ob-connect').get_attribute('aria-pressed'))

                # Simulated error state without clicking Connect.
                self.stub.state['session'] = dict(
                    self.stub.state['session'], running=False, phase='blocked', sites='closed',
                    code='nothing_worked', system_proxy=False, kill_switch=True, current=None, since=None)
                self.stub.state['auto'] = dict(self.stub.state['auto'], code='nothing_worked')
                self.stub.state['truth'] = dict(self.stub.state['truth'], sealed=True, goes_on=True)
                page.evaluate("() => document.dispatchEvent(new Event('visibilitychange'))")
                self._until(page, "() => document.querySelector('#ob-hero')?.dataset.phase === 'blocked'")
                self.assertIsNone(page.locator('#ob-connect').get_attribute('aria-pressed'))
                self._check_ax_tree_named(page)

                # Viewports: 1440, 200% zoom (720x450 and root 200% font), 390x844 + settings sheet reduced motion.
                for width, height in ((1440, 900), (720, 450), (390, 844)):
                    page.set_viewport_size({'width': width, 'height': height})
                    page.wait_for_timeout(150)
                    overflow = page.evaluate('() => document.documentElement.scrollWidth - document.documentElement.clientWidth')
                    self.assertLessEqual(overflow, 0, f'overflow {overflow} at {width}x{height} {theme}')
                page.locator('#shell-gear').press('Enter')
                page.wait_for_selector('#shell-menu[open]')
                running_anims = page.evaluate("() => document.getAnimations().filter(a => a.playState === 'running').length")
                self.assertEqual(running_anims, 0, 'animations must not run under prefers-reduced-motion: reduce')
                page.keyboard.press('Escape')
                page.wait_for_selector('#shell-menu:not([open])', state='attached')
                self.assertEqual(page.evaluate('() => document.activeElement?.id'), 'shell-gear')

                page.set_viewport_size({'width': 1440, 'height': 900})
                page.evaluate("() => { document.documentElement.style.fontSize = '200%'; }")
                page.wait_for_timeout(150)
                overflow = page.evaluate('() => document.documentElement.scrollWidth - document.documentElement.clientWidth')
                self.assertLessEqual(overflow, 0, f'overflow at 200% font size {theme}')
                self.assertEqual(errors, [])
                context.close()
                # Reset stub session for next subtest.
                self.stub.state['session'] = dict(
                    self.stub.state['session'], running=False, phase='idle', way=None,
                    sites='direct', code=None, kill_switch=False, current=None, since=None)
                self.stub.state['auto'] = dict(self.stub.state['auto'], code=None)
                self.stub.state['truth'] = dict(calls=None, address=None, other_vpn=False, partly=False, sealed=False)
