"""Regression checks for Ideas 138 and 243: first-run guidance, dead-end actions, and prominent help."""
from __future__ import annotations

import os
from pathlib import Path
import re
from runpy import run_path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / 'proxy_workbench' / 'ui'
FRONTEND = ROOT / 'frontend'
LOCALE_TOOL = run_path(str(ROOT / 'packaging' / 'locale_coverage.py'))

NEW_KEYS = (
    'workspace.unblock.ways.w.shareClose',
    'workspace.unblock.firstrun.goConnect',
    'workspace.unblock.firstrun.openConnect',
    'workspace.unblock.firstrun.clearSearch',
    'workspace.unblock.firstrun.allowFree',
    'workspace.unblock.firstrun.familyEmpty',
    'workspace.unblock.firstrun.ipNeedConnect',
    'workspace.unblock.firstrun.openGateway',
    'workspace.unblock.volunteer.noProgram',
    'workspace.unblock.volunteer.openSite',
    'quickStart.tryAnyCountry',
    'quickStart.openSources',
)
PACK_CODES = 'uk de es fr pt it pl tr zh ja fa ar hi id vi ko ur bn uz kk az my'.split()


class FirstRunAndHelpStaticTests(unittest.TestCase):
    def test_frontend_bundle_is_up_to_date(self):
        res = subprocess.run([sys.executable, str(FRONTEND / 'build.py'), '--check'],
                             capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_first_run_note_and_prominent_help_markup(self):
        entry = (FRONTEND / 'index' / 'entry.html').read_text(encoding='utf-8')
        unblock = (FRONTEND / 'index' / 'unblock.html').read_text(encoding='utf-8')
        family = (FRONTEND / 'index' / 'family.html').read_text(encoding='utf-8')
        github = (FRONTEND / 'index' / 'github.html').read_text(encoding='utf-8')

        self.assertIn('class="hint first-run-note" data-i18n="workspace.unblock.first.note"', entry)

        experts_pos = unblock.index('id="ob-experts"')
        others_pos = unblock.index('id="ob-ways-others"')
        self.assertLess(others_pos, experts_pos, '#ob-ways-others must sit outside #ob-experts')
        others_block = unblock[others_pos:unblock.index('workspace.unblock.ways.g.help')]
        self.assertIn('id="ob-ways-share-close" data-ob-open="help"', others_block)
        self.assertIn('id="ob-ways-volunteer" data-ob-open="volunteer"', others_block)

        self.assertIn('id="ob-keys-empty-connect"', unblock)
        self.assertIn('id="ob-log-empty-connect"', unblock)
        self.assertIn('id="ob-ip-connect"', unblock)
        self.assertIn('id="ob-volunteer-get"', unblock)
        self.assertIn('https://snowflake.torproject.org/', unblock)

        self.assertIn('id="ob-family-send-empty"', family)
        self.assertIn('id="ob-family-send-share"', family)

        share_view = github[github.index('data-gh-view="share"'):github.index('data-gh-view="lists"')]
        self.assertIn('id="gh-share-internet"', share_view)

    def test_volunteer_tile_is_outside_expert_group_in_all_tools(self):
        src = (FRONTEND / 'app' / 'all-tools.js').read_text(encoding='utf-8')
        connect_block = src[src.index('connect: {'):src.index('find: {')]
        net_block = src[src.index('net: {'):src.index('const TOOL_EXPERT')]
        self.assertIn("volunteer: ['users', 'amber', '#ob-volunteer > summary']", connect_block)
        self.assertNotIn('volunteer:', net_block)

    def test_dead_end_error_actions_are_wired(self):
        src = (UI / 'unblock.js').read_text(encoding='utf-8')
        for key in (
            "'err.carrierNat':",
            "'err.noPair':",
            "'err.terms':",
            "'tor.bridges':",
            "'err.system':",
            "'err.systemBusy':",
            "'err.noProxies':",
            "'err.noReserve':",
            "'err.program':",
        ):
            self.assertIn(key, src)
        # Check that report() guards circular buttons, maps err.noResolver -> openAdd, and gates program.choose on remembers().
        self.assertIn("'err.carrierNat': area === 'buy' ? [] : [...(area === 'help' ? [['meeting.title', () => openSection('help', 'help-meeting-box')]] : []), "
                      "['buy.title', () => openSection('buy')]]", src)
        self.assertIn("'err.noPair': area === 'guard' ? [] : [['shield.title', () => openSection('guard')]]", src)
        self.assertIn("'err.terms': area === 'warp' ? [] : [['warp.title', () => openSection('warp')]]", src)
        self.assertIn("'err.system': area === 'repair' ? [] : [['repair.title', () => openSection('repair')]]", src)
        self.assertIn("'err.pac': area === 'repair' ? [] : [['repair.title', () => openSection('repair')]]", src)
        self.assertIn("'err.dnsSystem': area === 'repair' ? [] : [['repair.title', () => openSection('repair')]]", src)
        self.assertIn("'err.noResolver': [['addKey', openAdd]]", src)
        self.assertIn("'err.noReserve': area === 'entry' ? [] : [['entry.title', () => openSection('entry')]]", src)
        self.assertIn("'err.program': area === 'volunteer' && remembers() ? [['program.choose', () => el('volunteer-program-choose')?.click()]] : []", src)
        self.assertIn("openAuto(true);", src)
        self.assertIn("firstrun.clearSearch", src)
        self.assertIn("firstrun.allowFree", src)
        self.assertIn("firstrun.ipNeedConnect", src)
        self.assertIn(": running() ? '' : label('firstrun.ipNeedConnect')", src)

    def test_quick_start_empty_next_action_is_wired(self):
        src = (UI / 'quick-start.js').read_text(encoding='utf-8')
        self.assertIn('quick-next-action', src)
        self.assertIn("tryAnyCountry", src)
        self.assertIn("openSources", src)

    def test_new_keys_present_in_all_24_languages(self):
        en_values = {}
        for name in ('en', 'ru'):
            text = (FRONTEND / 'app' / f'{name}.mjs').read_text(encoding='utf-8')
            for key in NEW_KEYS:
                match = re.search(rf"^\s*'{re.escape(key)}':\s*\"([^\"]+)\"", text, re.M)
                self.assertIsNotNone(match, f'{name}.mjs missing {key}')
                self.assertTrue(match.group(1).strip(), f'{name}.mjs empty {key}')
                if name == 'en':
                    en_values[key] = match.group(1).strip()
        for code in PACK_CODES:
            pack, duplicates = LOCALE_TOOL['read_pack'](UI / 'i18n' / f'{code}.js', code)
            self.assertEqual(duplicates, [], f'{code} has duplicate keys')
            for key in NEW_KEYS:
                self.assertIn(key, pack, f'{code}.js missing {key}')
                val = str(pack[key]).strip()
                self.assertTrue(val, f'{code}.js empty {key}')
                self.assertNotEqual(val, en_values[key], f'{code}.js {key} copied English')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class FirstRunAndHelpBrowserTests(unittest.TestCase):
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
            running=False, phase='stopped', mode='all', strategy='auto', code=None, reason=None, way=None,
            sites='direct', address_hidden=False, checks=[], device=False, domains=[], direct_domains=[],
            port=None, system_proxy=False, system_proxy_wanted=False, system_proxy_holder=None,
            kill_switch=False, up=0, down=0, since=None, stopping=False, selected=None, current=None)
        self.ub_base = ub_base
        self.browser = self.enterContext(sync_playwright()).chromium.launch(
            channel='chrome', headless=True, args=[
                '--disable-background-networking', '--disable-sync', '--disable-component-update',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(self.browser.close)

    def _new_page(self, lang='en'):
        context = self.browser.new_context(
            locale='ru-RU' if lang == 'ru' else 'en-US',
            service_workers='block',
            viewport={'width': 1440, 'height': 900},
        )
        self.addCleanup(context.close)
        holder = self
        context.route('**/*', lambda route: self.ub_base.Desktop.route(holder, route))
        page = context.new_page()
        page.set_default_timeout(10000)
        page.add_init_script(f"localStorage.setItem('proxy-workbench-lang', '{lang}');")
        return page

    def test_first_run_note_and_prominent_help_links(self):
        from playwright.sync_api import expect
        for lang, share_text, vol_text, note_part in (
            ('ru', 'Поделиться интернетом с близким', 'Помочь незнакомым людям', 'меню'),
            ('en', 'Share internet with someone close', 'Help people you do not know', 'menu'),
        ):
            with self.subTest(lang=lang):
                page = self._new_page(lang)
                page.goto(self.url)
                page.wait_for_selector('#first-run:not([hidden])')
                expect(page.locator('#first-run .first-run-note')).to_be_visible()
                expect(page.locator('#first-run .first-run-note')).to_contain_text(note_part)
                page.locator('#first-run-unblock').click()
                page.wait_for_selector('#page-unblock.active')
                page.wait_for_function("() => document.querySelector('#ob-hero')?.dataset.phase !== 'loading'", timeout=8000)
                self.assertNotIn('ob-simple', page.locator('#page-unblock').get_attribute('class'))

                page.locator('#ob-home-ways').click()
                share_btn = page.locator('#ob-ways-share-close')
                vol_btn = page.locator('#ob-ways-volunteer')
                expect(share_btn).to_be_visible()
                expect(share_btn).to_contain_text(share_text)
                expect(vol_btn).to_be_visible()
                expect(vol_btn).to_contain_text(vol_text)
                expect(page.locator('#ob-experts')).not_to_have_attribute('open', '')

                share_btn.click()
                expect(page.locator('#ob-help')).to_be_visible()
                page.keyboard.press('Escape')
                vol_btn.click()
                expect(page.locator('#ob-volunteer')).to_be_visible()
                expect(page.locator('#ob-volunteer-get')).to_be_visible()
                expect(page.locator('#ob-volunteer-get a')).to_have_attribute('href', 'https://snowflake.torproject.org/')
                page.keyboard.press('Escape')

                page.locator('#ob-ways .ob-promo').click()
                expect(page.locator('#gh-share-internet')).to_be_visible()
                expect(page.locator('#gh-share-internet')).to_contain_text(share_text)
                page.locator('#gh-share-internet').click()
                expect(page.locator('#ob-help')).to_be_visible()

    def test_empty_states_and_carrier_nat_have_next_step_buttons(self):
        from playwright.sync_api import expect
        self.stub.replies['countries'] = dict(
            ok=True, countries=[], usual=[], chosen='', read_at=None, unnamed=0,
            due=False, read_asks=False, order='speed', banned=0, reading=False,
        )
        self.stub.replies['sharing.preview'] = dict(ok=False, code='carrier_nat')
        page = self._new_page('en')
        page.goto(self.url)
        page.wait_for_selector('#first-run:not([hidden])')
        page.locator('#first-run-unblock').click()
        page.wait_for_selector('#page-unblock.active')
        page.wait_for_function("() => document.querySelector('#ob-hero')?.dataset.phase !== 'loading'", timeout=8000)

        # Countries empty pre-consent hint + empty search clear button
        page.locator('#ob-tile-country').click()
        page.wait_for_selector('#ob-panel[open]')
        expect(page.locator('#ob-country-hint button')).to_have_text('Connect for free')
        page.locator('#ob-country-find').fill('zzzzzz')
        clear_btn = page.locator('#ob-country-lists button', has_text='Show all countries')
        expect(clear_btn).to_be_visible()
        clear_btn.click()
        expect(page.locator('#ob-country-find')).to_have_value('')
        page.keyboard.press('Escape')

        # Keys empty state next step
        page.locator('#ob-home-ways').click()
        page.locator('#ob-experts summary').click()
        page.locator('#ob-experts [data-ob-open="keys"]').click()
        expect(page.locator('#ob-keys-empty-connect')).to_be_visible()
        page.locator('#ob-keys-empty-connect').click()
        expect(page.locator('#ob-connect')).to_be_visible()

        # Log empty state next step
        page.locator('#ob-home-ways').click()
        page.locator('#ob-experts [data-ob-open="more"]').click()
        page.locator('#ob-panel [data-ob-open="log"]').click()
        expect(page.locator('#ob-log-empty-connect')).to_be_visible()
        page.locator('#ob-log-empty-connect').click()
        expect(page.locator('#ob-connect')).to_be_visible()

        # IP panel disconnected next step
        page.locator('#ob-home-ways').click()
        page.locator('#ob-ways [data-ob-open="ip"]').click()
        expect(page.locator('#ob-ip-now')).to_contain_text('Connect on the main page first')
        expect(page.locator('#ob-ip-connect')).to_be_visible()
        page.locator('#ob-ip-connect').click()
        expect(page.locator('#ob-connect')).to_be_visible()

        # Family empty send state next step
        page.locator('#ob-home-ways').click()
        page.locator('#ob-ways [data-ob-open="family"]').click()
        page.locator('#ob-family-send > summary').click()
        expect(page.locator('#ob-family-send-empty')).to_be_visible()
        page.locator('#ob-family-send-share').click()
        expect(page.locator('#ob-help')).to_be_visible()

        # carrier_nat dead-end error opens #ob-buy
        page.locator('#ob-help-preview').click()
        buy_btn = page.locator('#ob-help-message button', has_text='A safe VPN of your own')
        expect(buy_btn).to_be_visible()
        buy_btn.click()
        expect(page.locator('#ob-buy')).to_be_visible()

    def test_country_allow_free_opens_consent_even_when_already_asked(self):
        from playwright.sync_api import expect
        self.stub.state['auto'] = dict(asked=True, running=False, steps=[], code=None,
                                       network=None, installing=False, address_open=False)
        self.stub.state['options']['allow_public'] = False
        self.stub.replies['countries'] = dict(
            ok=True, countries=[], usual=[], chosen='', read_at=None, unnamed=0,
            due=False, read_asks=False, order='speed', banned=0, reading=False,
        )
        page = self._new_page('en')
        page.goto(self.url)
        page.wait_for_selector('#first-run:not([hidden])')
        page.locator('#first-run-unblock').click()
        page.wait_for_selector('#page-unblock.active')
        page.wait_for_function("() => document.querySelector('#ob-hero')?.dataset.phase !== 'loading'", timeout=8000)
        page.locator('#ob-tile-country').click()
        page.wait_for_selector('#ob-panel[open]')
        page.locator('#ob-country-hint button', has_text='Connect for free').click()
        expect(page.locator('#ob-find')).to_be_visible()
        self.assertNotIn('auto.start', self.stub.actions())

    def test_ip_panel_hides_connect_prompt_while_starting_without_current(self):
        from playwright.sync_api import expect
        self.stub.state['session'].update(running=True, phase='starting', current=None)
        page = self._new_page('en')
        page.goto(self.url)
        page.wait_for_selector('#first-run:not([hidden])')
        page.locator('#first-run-unblock').click()
        page.wait_for_selector('#page-unblock.active')
        page.wait_for_function("() => document.querySelector('#ob-hero')?.dataset.phase !== 'loading'", timeout=8000)
        page.locator('#ob-home-ways').click()
        page.locator('#ob-ways [data-ob-open="ip"]').click()
        expect(page.locator('#ob-ip-now')).not_to_contain_text('Connect on the main page first')
        expect(page.locator('#ob-ip-connect')).to_be_hidden()

    def test_report_circular_no_resolver_and_remote_program_choose(self):
        from playwright.sync_api import expect
        self.stub.replies['warp.register'] = dict(ok=False, code='terms_required')
        self.stub.replies['dns.status'] = dict(ok=False, code='no_working_resolver')
        self.stub.replies['volunteer.preview'] = dict(ok=False, code='program_not_found')
        # Remote-like mode: remembers() checks `'saved' in view`.
        self.stub.state.pop('saved', None)
        self.stub.state['capabilities'] = dict(device=True)
        page = self._new_page('en')
        page.goto(self.url)
        page.wait_for_selector('#first-run:not([hidden])')
        page.locator('#first-run-unblock').click()
        page.wait_for_selector('#page-unblock.active')
        page.wait_for_function("() => document.querySelector('#ob-hero')?.dataset.phase !== 'loading'", timeout=8000)

        # no_resolver in DNS offers "Add a server", NOT "Fix internet after a VPN"
        page.locator('#ob-home-ways').click()
        page.locator('#ob-ways [data-ob-open="dns"]').click()
        expect(page.locator('#ob-dns-message button', has_text='Add a server')).to_be_visible()
        expect(page.locator('#ob-dns-message button', has_text='Fix internet after a VPN')).to_have_count(0)
        page.locator('#ob-close').click()

        # err.program in volunteer hides Choose... when remembers() is false
        page.locator('#ob-ways-volunteer').click()
        page.locator('#ob-volunteer-form button[type="submit"]').click()
        expect(page.locator('#ob-volunteer-message')).to_be_visible()
        expect(page.locator('#ob-volunteer-message button', has_text='Choose…')).to_have_count(0)
        page.locator('#ob-close').click()

        # err.terms inside #ob-warp must not offer a circular button back to WARP
        page.locator('#ob-experts summary').click()
        page.locator('#ob-experts [data-ob-open="warp"]').click()
        page.locator('#ob-warp-agree').check()
        page.locator('#ob-warp-run').click()
        expect(page.locator('#ob-warp-message')).to_be_visible()
        expect(page.locator('#ob-warp-message button', has_text='Free Cloudflare WARP key')).to_have_count(0)

    def test_quick_start_next_action_clears_country_and_opens_sources(self):
        from playwright.sync_api import expect
        context = self.browser.new_context(
            locale='en-US', service_workers='block', viewport={'width': 1280, 'height': 800}
        )
        self.addCleanup(context.close)
        qstate = {'started': False}

        def route(r):
            u = r.request.url
            if not u.startswith(self.url):
                return r.abort()
            if 'api/state/stream' in u:
                return r.abort()
            if u == self.url + 'api/start':
                qstate['started'] = True
                return r.fulfill(json={'ok': True, 'id': 'q-empty-1'})
            if u.startswith(self.url + 'api/state') and qstate['started']:
                return r.fulfill(json={
                    'running': False,
                    'job': {'id': 'q-empty-1', 'exit_code': 0},
                    'progress': {'phase': 'done', 'found': 0, 'passed': 0, 'generation': 1},
                    'export': {'generation': 1, 'published': True, 'stale': False, 'available': 0},
                    'downloads': [],
                })
            return self.ub_base.Desktop.route(self, r)

        context.route('**/*', route)
        page = context.new_page()
        page.set_default_timeout(10000)
        page.add_init_script("localStorage.setItem('proxy-workbench-lang', 'en');")
        page.goto(self.url)
        page.wait_for_selector('#first-run:not([hidden])')
        page.locator('#first-run-scan').click()
        page.wait_for_function("() => document.querySelector('#page-scan')?.classList.contains('active') && document.querySelector('#quick-run') && !document.querySelector('#quick-run').disabled", timeout=8000)
        page.evaluate("""() => {
            const g = document.querySelector('#quick-goal');
            if (g) { g.value = 'youtube'; g.dispatchEvent(new Event('change')); }
            const c = document.querySelector('#quick-countries');
            if (c) { c.value = 'DE'; c.dispatchEvent(new Event('change')); }
        }""")
        page.locator('#quick-run').click()
        btn = page.locator('#quick-next-action')
        expect(btn).to_be_visible()
        expect(btn).to_have_text('Try any country')
        btn.click()
        expect(page.locator('#quick-countries')).to_have_value('')
        expect(btn).to_be_hidden()
        expect(page.locator('#quick-run')).to_be_focused()

        # Empty country -> "Check sources" opens #page-sources
        page.locator('#quick-run').click()
        expect(btn).to_be_visible()
        expect(btn).to_have_text('Check sources')
        btn.click()
        expect(page.locator('#page-sources')).to_have_class(re.compile(r'\bactive\b'))


if __name__ == '__main__':
    unittest.main()
