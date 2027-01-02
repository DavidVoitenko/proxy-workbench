"""Static and Chrome Playwright tests for the site-doctor two-card UI (4.8.0)."""
from __future__ import annotations

from collections import Counter
import json
import os
from pathlib import Path
import re
from runpy import run_path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.unblock.servers.test_unblock_ui import Stub, node


UI = web_support.ROOT / 'proxy_workbench' / 'ui'
JS = web_support.ROOT / 'frontend' / 'app' / 'site-doctor.js'
HTML = web_support.ROOT / 'frontend' / 'index' / 'site-doctor.html'
CSS = web_support.ROOT / 'frontend' / 'style' / 'site-doctor.css'
TEXTS = web_support.ROOT / '.loop' / 'texts.json'


class SiteDoctorSourceTests(unittest.TestCase):
    def catalogs(self):
        tool = web_support.ROOT / 'packaging' / 'locale_coverage.py'
        return {code: values for code, (values, _) in run_path(str(tool))['catalogs'](UI).items()}

    def test_syntax_no_html_sinks_no_inline_styles_and_unique_ids(self):
        if shutil.which('node'):
            subprocess.run(['node', '--check', str(UI / 'app.js')], check=True, capture_output=True, timeout=60)
            subprocess.run(['node', '--check', str(UI / 'unblock.js')], check=True, capture_output=True, timeout=60)
        source = JS.read_text(encoding='utf-8')
        for sink in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write', 'style='):
            self.assertNotIn(sink, source)
        html_source = HTML.read_text(encoding='utf-8')
        self.assertNotIn('style=', html_source)
        ids = Counter(re.findall(r'\sid="([^"]+)"', (UI / 'index.html').read_text(encoding='utf-8')))
        self.assertEqual([name for name, count in ids.items() if count > 1], [])

    def test_en_ru_and_texts_json_match_without_em_dash(self):
        cats = self.catalogs()
        en = {k: v for k, v in cats['en'].items() if k.startswith('workspace.siteDoctor.')}
        ru = {k: v for k, v in cats['ru'].items() if k.startswith('workspace.siteDoctor.')}
        self.assertGreaterEqual(len(en), 70)
        self.assertEqual(set(en), set(ru))
        changes = json.loads(TEXTS.read_text(encoding='utf-8'))
        self.assertEqual(set(changes), set(en))
        placeholders = lambda text: set(re.findall(r'\{(\w+)\}', text))
        for key in en:
            with self.subTest(key=key):
                self.assertTrue(en[key].strip())
                self.assertTrue(ru[key].strip())
                self.assertEqual(placeholders(en[key]), placeholders(ru[key]))
                self.assertNotIn('\u2014', en[key])
                self.assertNotIn('\u2014', ru[key])
                self.assertEqual(changes[key]['en'], en[key])
                self.assertEqual(changes[key]['ru'], ru[key])
                self.assertTrue(changes[key]['where'].strip())


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class SiteDoctorChromeTests(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        from proxy_workbench.web.panels import OwnerPanelsMixin

        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url = f'http://127.0.0.1:{self.server.server.server_port}/'
        self.stub = Stub()
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None)
        self.stub.state['nodes'] = [
            node(1, name='Server A'),
            node(2, name='Server B'),
        ]
        self.stub.state['session'].update(
            running=True, phase='connected', mode='all', port=17890,
            current=dict(id='n1', name='Server A', latency_ms=42),
        )
        self.stub.state['options'].update(
            mode='all', strategy='auto', must_open=['own.example'], hide_address=False, shield='one',
        )
        self.stub.state['pins'] = dict(enabled=False, paused=None, items=[], waiting=[])
        self.stub.state['first_way'] = dict(enabled=False, blocked=False, paused=None, usual='vpn', waiting=0, kept=[], items=[])

        def on_check(body):
            checks = []
            for site in body['sites']:
                if site == 'instagram.com':
                    checks.append(dict(site=site, ok=False, code='site_refused'))
                elif site == 'chatgpt.com':
                    checks.append(dict(site=site, ok=False, code='site_captcha', service='chatgpt'))
                else:
                    checks.append(dict(site=site, ok=True, code=None))
            return self.stub.job('sites.check', lambda: None, dict(through=True, country='NL', checks=checks))

        self.stub.replies['sites.check'] = on_check
        self.stub.replies['sites.retry'] = lambda body: self.stub.job(
            'sites.retry', lambda: None,
            dict(site=body['site'], previous='n1', before='site_refused', current='n2', changed=True, code=None),
        )
        self.slow_code = 'site'
        self.stub.replies['sites.slow'] = lambda body: self.stub.job(
            'sites.slow', lambda: None,
            dict(code=self.slow_code, site_ms=920, reference_ms=80, status=403 if self.slow_code == 'site' else 0,
                 other_ms=90 if self.slow_code == 'server' else 900, peers=2 if self.slow_code == 'network' else 1, bytes=2048),
        )
        self.stub.replies['media.check'] = lambda body: self.stub.job(
            'media.check', lambda: None,
            dict(through=True, country='NL', checks=[
                dict(site='www.capcut.com', ok=False, code='site_country', part='/templates', service='capcut'),
                dict(site='www.youtube.com', ok=True, code=None, part='/watch?v=jNQXAC9IVRw', service='youtube'),
            ]),
        )

        def on_pin(body):
            self.stub.state['pins'] = dict(
                enabled=True, paused=None, waiting=[],
                items=[dict(site=body['site'], server=body.get('id') or 'n1', name='Server A', state='active', reason=None)],
            )
            return dict(ok=True, **self.stub.state['pins'])

        def on_unpin(body):
            self.stub.state['pins'] = dict(enabled=False, paused=None, waiting=[], items=[])
            return dict(ok=True, **self.stub.state['pins'])

        def on_pin_answer(body):
            if body['choice'] == 'unpin':
                self.stub.state['pins'] = dict(enabled=False, paused=None, waiting=[], items=[])
            elif body['choice'] == 'switch':
                self.stub.state['pins'] = dict(
                    enabled=True, paused=None, waiting=[],
                    items=[dict(site=body['site'], server=body.get('id') or 'n2', name='Server B', state='active', reason=None)],
                )
            else:
                self.stub.state['pins']['waiting'][0]['waiting'] = True
            return dict(ok=True, **self.stub.state['pins'])

        self.stub.replies['site.pin'] = on_pin
        self.stub.replies['site.unpin'] = on_unpin
        self.stub.replies['site.pin.answer'] = on_pin_answer

        self.errors = []
        pw = self.enterContext(sync_playwright())
        self.browser = pw.chromium.launch(headless=True, channel='chrome')
        self.addCleanup(self.browser.close)
        self.page = self.browser.new_page(viewport=dict(width=1280, height=900), locale='en-US')
        self.page.on('pageerror', lambda exc: self.errors.append(str(exc)))
        # Match existing Chrome tests (e.g. test_network_ui.py): fail on page errors and app console errors,
        # ignoring Chrome's pre-existing sandboxed about:blank iframe notice from unrelated panels.
        self.page.on(
            'console',
            lambda msg: self.errors.append(msg.text)
            if msg.type == 'error' and "Blocked script execution in 'about:blank'" not in msg.text
            else None,
        )

        def route(request):
            url = request.request.url
            if url.startswith(self.url + 'api/unblock'):
                body = request.request.post_data_json or {}
                request.fulfill(status=200, content_type='application/json', body=json.dumps(self.stub.handle(body)))
            elif url.startswith(self.url + 'api/settings'):
                request.fulfill(status=200, content_type='application/json', body=json.dumps(dict(ok=True)))
            elif url.startswith(self.url + 'api/state'):
                request.fulfill(status=200, content_type='application/json', body=json.dumps(dict(ok=True, running=False)))
            elif url.startswith(self.url + 'api/collections'):
                request.fulfill(status=200, content_type='application/json', body=json.dumps(dict(ok=True, collections=[])))
            elif url.startswith(self.url + 'api/desktop'):
                request.fulfill(status=200, content_type='application/json', body=json.dumps(dict(ok=True, autostart=dict(supported=False, enabled=False))))
            elif url.startswith(self.url):
                request.continue_()
            else:
                request.abort()

        self.page.route('**/*', route)

    def open_home(self):
        self.page.goto(self.url + '#unblock', wait_until='domcontentloaded')
        self.page.evaluate("() => { try { localStorage.setItem('proxy-workbench-lang', 'en'); } catch {} }")
        self.page.reload(wait_until='domcontentloaded')
        self.page.wait_for_selector('#page-unblock.ob-ready', timeout=10000)
        self.page.wait_for_selector('#ob-sd-hero-open', state='visible', timeout=10000)

    def test_two_cards_all_answers_pin_waiting_and_entrances_wide_and_narrow(self):
        from playwright.sync_api import expect

        self.open_home()
        # Wide viewport check.
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))

        # Entrance 1: Hero "What opens" button.
        self.page.locator('#ob-sd-hero-open').click()
        panel = self.page.locator('#ob-site-doctor')
        expect(panel).to_be_visible()

        # Card 1: Popular sites + AI + user's own site.
        expect(panel.locator('#ob-sd-opens-list .ob-sd-row[data-site="youtube.com"]')).to_be_visible()
        expect(panel.locator('#ob-sd-opens-list .ob-sd-row[data-site="web.telegram.org"]')).to_be_visible()
        expect(panel.locator('#ob-sd-opens-list .ob-sd-row[data-site="instagram.com"]')).to_be_visible()
        expect(panel.locator('#ob-sd-opens-list .ob-sd-row[data-site="chatgpt.com"]')).to_be_visible()
        expect(panel.locator('#ob-sd-opens-list .ob-sd-row[data-site="own.example"]')).to_be_visible()

        # Run Card 1 check and verify all 3 answers.
        panel.locator('#ob-sd-opens-run').click()
        expect(panel.locator('.ob-sd-row[data-site="youtube.com"] .ob-sd-badge')).to_have_text('Opens', timeout=10000)
        expect(panel.locator('.ob-sd-row[data-site="instagram.com"] .ob-sd-badge')).to_have_text('Does not open')
        expect(panel.locator('.ob-sd-row[data-site="chatgpt.com"] .ob-sd-badge')).to_have_text('Wants to see that you are a human')

        # Tap closed site -> starts sites.retry and keeps connection.
        # Keep stub's current server in sync with retry's switched server 'n2'.
        self.stub.replies['sites.retry'] = lambda body: (
            self.stub.state['session'].update(current=dict(id='n2', name='Server B', latency_ms=50))
            or self.stub.job(
                'sites.retry', lambda: None,
                dict(site=body['site'], previous='n1', before='site_refused', current='n2', changed=True, code=None),
            )
        )
        panel.locator('.ob-sd-row[data-site="instagram.com"] .ob-sd-row-fix').click()
        expect(panel.locator('.ob-sd-row[data-site="instagram.com"] .ob-sd-badge')).to_have_text('Opens', timeout=10000)
        self.assertIn('sites.retry', [c['action'] for c in self.stub.calls])
        # Verify the old server's verdicts were cleared (youtube.com is Not checked until re-checked on n2).
        expect(panel.locator('.ob-sd-row[data-site="youtube.com"] .ob-sd-badge')).to_have_text('Not checked')

        # Card 2: site / server / network / ok / unknown sentences.
        for code, expected in (
            ('site', 'The site itself is the problem'),
            ('server', 'The current server is the problem'),
            ('network', 'Your network is the problem'),
            ('ok', 'Both the site and the server answered quickly'),
            ('unknown', 'Not enough data to blame one side'),
        ):
            self.slow_code = code
            panel.locator('#ob-sd-host').fill('shop.example')
            panel.locator('#ob-sd-slow-run').click()
            expect(panel.locator('#ob-sd-slow-title')).to_have_text(expected, timeout=10000)

        # Next step: Check video.
        panel.locator('#ob-sd-media-btn').click()
        expect(panel.locator('#ob-sd-media-list')).to_contain_text('Blocked in this country', timeout=10000)
        expect(panel.locator('#ob-sd-media-list')).to_contain_text('www.youtube.com')

        # Next step: Pin a server and remove it.
        panel.locator('#ob-sd-host').fill('chatgpt.com')
        panel.locator('#ob-sd-pin-btn').click()
        expect(panel.locator('#ob-sd-pins-list')).to_contain_text('chatgpt.com', timeout=10000)
        panel.locator('#ob-sd-pins-list button').click()
        expect(panel.locator('#ob-sd-pins-empty')).to_be_visible(timeout=10000)

        # Disappeared pinned server question (wait -> switch).
        self.stub.state['pins'] = dict(
            enabled=True, paused=None,
            items=[dict(site='claude.ai', server='n1', name='Server A', state='waiting', reason='node_unavailable')],
            waiting=[dict(site='claude.ai', server='n1', name='Server A', reason='node_unavailable', choices=['wait', 'switch', 'unpin'])],
        )
        self.page.evaluate('() => pwbSiteDoctor.applyState(' + json.dumps(self.stub.state) + ')')
        expect(panel.locator('#ob-sd-waiting')).to_be_visible()
        panel.locator('#ob-sd-waiting button', has_text='Switch server').click()
        expect(panel.locator('#ob-sd-pins-list')).to_contain_text('Server B', timeout=10000)

        # Narrow viewport (375x812): zero horizontal overflow.
        self.page.set_viewport_size(dict(width=375, height=812))
        self.page.wait_for_timeout(150)
        self.assertFalse(self.page.evaluate('document.documentElement.scrollWidth > innerWidth'))

        # Close panel, verify entrance from "Connected, but nothing opens" in #help-tree.
        self.page.locator('#ob-close').click()
        self.page.evaluate('() => showTab("help")')
        self.page.locator('#help-tree details[data-help="computer"] > summary').click()
        self.page.locator('#help-tree details[data-help="nothing"] > summary').click()
        help_btn = self.page.locator('#help-tree details[data-help="nothing"] .ob-sd-help-open')
        expect(help_btn).to_be_visible()
        help_btn.click()
        expect(panel).to_be_visible()

        # Check Russian language switch updates the button text (using real setLang path).
        # Because sites.retry switched n1 -> n2 and kept only the retried host (size=1),
        # before server change the button shows "Проверить снова", and switching server clears it to "Проверить сейчас".
        self.stub.state['session']['current'] = dict(id='n2', name='Server B', latency_ms=50)
        self.page.evaluate('() => { if (typeof setLang === "function") setLang("ru"); else { lang = "ru"; document.dispatchEvent(new Event("pwb:language")); } }')
        expect(panel.locator('#ob-sd-opens-run')).to_have_text('Проверить снова')
        self.stub.state['session']['current'] = dict(id='n3', name='Server C', latency_ms=60)
        self.page.evaluate('() => pwbSiteDoctor.applyState(' + json.dumps(self.stub.state) + ')')
        expect(panel.locator('#ob-sd-opens-run')).to_have_text('Проверить сейчас')
        self.assertEqual(self.errors, [])

    def test_url_scrub_alias_pin_stale_clear_paused_waiting_and_rtl(self):
        from playwright.sync_api import expect

        self.open_home()
        self.page.locator('#ob-sd-hero-open').click()
        panel = self.page.locator('#ob-site-doctor')
        expect(panel).to_be_visible()

        # URL with secret query token must be stripped to hostname and never echoed.
        panel.locator('#ob-sd-host').fill('https://Shop.Example/login?token=secret123#frag')
        panel.locator('#ob-sd-slow-run').click()
        expect(panel.locator('#ob-sd-slow-title')).to_have_text('The site itself is the problem', timeout=10000)
        expect(panel.locator('#ob-sd-host')).to_have_value('shop.example')
        self.assertNotIn('secret123', panel.inner_text())

        # AI alias without a dot resolves to its canonical domain when pinning.
        panel.locator('#ob-sd-host').fill('chatgpt')
        panel.locator('#ob-sd-pin-btn').click()
        expect(panel.locator('#ob-sd-host')).to_have_value('chatgpt.com', timeout=10000)
        expect(panel.locator('#ob-sd-pins-list')).to_contain_text('chatgpt.com', timeout=10000)

        # Paused pin shows plain text, never raw 'shield_on'.
        self.stub.state['pins'] = dict(
            enabled=True, paused='shield_on', waiting=[],
            items=[dict(site='chatgpt.com', server='n1', name='Server A', state='paused', reason='shield_on')],
        )
        self.page.evaluate('() => pwbSiteDoctor.applyState(' + json.dumps(self.stub.state) + ')')
        expect(panel.locator('#ob-sd-pins-paused')).to_be_visible()
        self.assertNotIn('shield_on', panel.locator('#ob-sd-pins-paused').inner_text())

        # Waiting card with no alternative hides Switch server; Keep waiting toggles to disabled Waiting state.
        self.stub.state['nodes'] = [node(1, name='Server A')]
        self.stub.state['pins'] = dict(
            enabled=True, paused=None,
            items=[dict(site='claude.ai', server='n1', name='Server A', state='waiting', reason='node_unavailable')],
            waiting=[dict(site='claude.ai', server='n1', name='Server A', reason='node_unavailable', waiting=False, choices=['wait', 'switch', 'unpin'])],
        )
        self.page.evaluate('() => pwbSiteDoctor.applyState(' + json.dumps(self.stub.state) + ')')
        expect(panel.locator('#ob-sd-waiting button', has_text='Switch server')).to_have_count(0)
        panel.locator('#ob-sd-waiting button', has_text='Keep waiting').click()
        expect(panel.locator('#ob-sd-waiting button', has_text='Waiting for server')).to_be_disabled(timeout=10000)

        # Card 1 stale verdicts clear when server switches.
        self.stub.state['nodes'] = [node(1, name='Server A'), node(2, name='Server B')]
        self.page.evaluate('() => pwbSiteDoctor.applyState(' + json.dumps(self.stub.state) + ')')
        panel.locator('#ob-sd-opens-run').click()
        expect(panel.locator('.ob-sd-row[data-site="youtube.com"] .ob-sd-badge')).to_have_text('Opens', timeout=10000)
        self.stub.state['session']['current'] = dict(id='n2', name='Server B', latency_ms=55)
        self.page.evaluate('() => pwbSiteDoctor.applyState(' + json.dumps(self.stub.state) + ')')
        expect(panel.locator('.ob-sd-row[data-site="youtube.com"] .ob-sd-badge')).to_have_text('Not checked', timeout=10000)

        # Check ru and ar (RTL) on 390 and 1280 in both light and dark themes.
        for code, is_rtl in (('ru', False), ('ar', True)):
            self.page.evaluate(f'''() => {{
                lang = {json.dumps(code)};
                document.documentElement.dir = {json.dumps('rtl' if is_rtl else 'ltr')};
                document.dispatchEvent(new Event("pwb:language"));
            }}''')
            for theme in ('light', 'dark'):
                self.page.evaluate(f'() => document.documentElement.setAttribute("data-theme", {json.dumps(theme)})')
                for width, height in ((390, 844), (1280, 900)):
                    self.page.set_viewport_size(dict(width=width, height=height))
                    self.page.wait_for_timeout(100)
                    overflow = self.page.evaluate('document.documentElement.scrollWidth > innerWidth')
                    self.assertFalse(overflow, f'overflow for {code} {theme} {width}x{height}')
        self.assertEqual(self.errors, [])


if __name__ == '__main__':
    unittest.main()
