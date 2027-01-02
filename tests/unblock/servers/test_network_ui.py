"""Tests for 4.5.0 network checks, optional modes, conflicts, OONI links and antivirus steps."""
from collections import Counter
import os
from pathlib import Path
import re
from runpy import run_path
import shutil
import subprocess
import tempfile
import time
import unittest
from unittest import mock

from tests.support import web_support
from tests.support.offline_guard import offline_network
from tests.unblock.servers.test_unblock_ui import Stub, node, passed


UI = web_support.ROOT / 'proxy_workbench' / 'ui'
NET_UI = web_support.ROOT / 'frontend' / 'app' / 'network-ui.js'


class Source(unittest.TestCase):
    def catalogs(self):
        tool = web_support.ROOT / 'packaging' / 'locale_coverage.py'
        return {code: values for code, (values, _) in run_path(str(tool))['catalogs'](UI).items()}

    def test_script_syntax_and_no_html_sinks(self):
        if shutil.which('node'):
            subprocess.run(['node', '--check', str(UI / 'app.js')], check=True, capture_output=True, timeout=60)
        source = NET_UI.read_text(encoding='utf-8')
        for sink in ('innerHTML', 'outerHTML', 'insertAdjacentHTML', 'document.write'):
            self.assertNotIn(sink, source)

    def test_net_ui_keys_match_between_en_and_ru_without_em_dash(self):
        cats = self.catalogs()
        en = {k: v for k, v in cats['en'].items() if k.startswith('workspace.netUi.')}
        ru = {k: v for k, v in cats['ru'].items() if k.startswith('workspace.netUi.')}
        self.assertGreaterEqual(len(en), 70)
        self.assertEqual(set(en), set(ru))
        placeholders = lambda text: set(re.findall(r'\{(\w+)\}', text))
        for key in en:
            with self.subTest(key=key):
                self.assertTrue(en[key].strip())
                self.assertTrue(ru[key].strip())
                self.assertEqual(placeholders(en[key]), placeholders(ru[key]))
                self.assertNotIn('\u2014', en[key])
                self.assertNotIn('\u2014', ru[key])

    def test_the_better_way_speaks_every_language(self):
        cats = self.catalogs()
        en = {key: text for key, text in cats['en'].items() if key.startswith('workspace.firstWay.')}
        self.assertEqual(len(en), 24)
        for code, words in cats.items():
            for key, text in en.items():
                with self.subTest(code=code, key=key):
                    self.assertTrue(words[key].strip())
                    self.assertEqual(Counter(re.findall(r'\{\w+\}', words[key])), Counter(re.findall(r'\{\w+\}', text)))
                    self.assertNotIn('\u2014', words[key])
                    if code != 'en':
                        self.assertNotEqual(words[key], text)
            self.assertIn(words['workspace.netUi.modes.weakTitle'], words['workspace.firstWay.waitWeak'])

    def test_unique_dom_ids(self):
        ids = Counter(re.findall(r'\sid="([^"]+)"', (UI / 'index.html').read_text(encoding='utf-8')))
        self.assertEqual([name for name, count in ids.items() if count > 1], [])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class NetworkUi(unittest.TestCase):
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
        self.stub.state.update(
            auto=dict(asked=True, running=False, steps=[], code=None),
            options=dict(
                mode='all', strategy='auto', domains=[], direct_domains=[], chain=[],
                system_proxy=True, kill_switch=False, allow_public=False, use_desync=False,
                hide_address=False, device=False, shield='one',
                weak_link=False, strict_network=False, two_paths=False,
            ),
        )
        self.stub.replies['network.conflicts'] = dict(ok=True, code=None, name=None, proxy=False, next=None)
        self.stub.replies['network.suggest'] = dict(
            ok=True, suggestion=None,
            hourly=dict(
                normal=dict(probes=180, site_checks=12, sample_bytes=491520),
                weak_link=dict(probes=40, site_checks=3, sample_bytes=122880),
            ),
        )
        self.blocked_external = []
        self.addCleanup(self.assertEqual, self.blocked_external, [])
        self.addCleanup(self.assertEqual, self.stub.refused, [])
        playwright = self.enterContext(sync_playwright())
        self.browser = playwright.chromium.launch(headless=True, args=[
            '--disable-gpu', '--disable-background-networking', '--disable-sync'])
        self.addCleanup(self.browser.close)
        self.page = self._new_page('en-US')

    def _new_page(self, locale='en-US', viewport=None, theme=None):
        page = self.browser.new_page(
            locale=locale,
            service_workers='block',
            viewport=viewport or dict(width=1440, height=900),
        )
        page.set_default_timeout(8000)
        if theme:
            page.add_init_script(f"localStorage.setItem('proxy-workbench-theme', {theme!r});")
        page.route('**/*', self.route)
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        self.addCleanup(self.assertEqual, errors, [])
        self.addCleanup(page.close)
        return page

    def route(self, route):
        request = route.request
        if not request.url.startswith(self.url):
            self.blocked_external.append(request.url)
            return route.abort()
        if request.url != self.url + 'api/unblock':
            return route.continue_()
        body = request.post_data_json
        route.fulfill(json=self.stub.handle(body))

    def connect(self, **extra):
        self.stub.state['nodes'] = [node(1, name='One', country='DE', last=passed(40)), node(2, name='Two', country='NL', last=passed(60))]
        self.stub.state['session'].update(
            running=True, phase='connected', way='key', mode='all', sites='connection',
            device=False, system_proxy=True, address_hidden=True, since=int(time.time()) - 120,
            port=17890, current=dict(id='n1', name='One', country='DE', latency_ms=40, source='personal', tool=None),
            weak_link=False, strict_network=False, two_paths=False,
            **extra,
        )

    def open(self, sheet='', page=None):
        target = page or self.page
        target.goto(self.url + ('?ob=' + sheet if sheet else '') + '#unblock')
        target.locator('#ob-' + (sheet.split('/', 1)[0] or 'home')).wait_for()

    def test_video_check_progress_cancel_verdicts_and_errors(self):
        from playwright.sync_api import expect
        self.connect()
        self.stub.steps = 3
        self.stub.replies['cancel'] = dict(ok=True)
        self.stub.replies['check.video'] = lambda body: self.stub.job(
            'check.video', lambda: None,
            dict(status='ok', mbps=24.5, max_pause_ms=140, bytes=8000000),
        )
        self.open('check')
        self.page.locator('#ob-video-run').click()
        expect(self.page.locator('#ob-video-progress')).to_be_visible()
        expect(self.page.locator('#ob-video-cancel')).to_be_visible()
        expect(self.page.locator('#ob-video-verdict')).to_have_text('Video should play smoothly through this server.', timeout=8000)
        details = self.page.locator('#ob-video-details')
        expect(details).to_be_visible()
        expect(details).not_to_have_attribute('open', '')
        details.locator('summary').click()
        expect(details).to_contain_text('24.5 Mbit/s')
        expect(details).to_contain_text('140 ms')

        # Slow and stalls verdicts
        for status, phrase in (
            ('slow', 'Data flows steadily, but speed is low.'),
            ('stalls', 'Video may freeze or stop on this server.'),
        ):
            self.stub.steps = 1
            self.stub.replies['check.video'] = lambda body, s=status: self.stub.job(
                'check.video', lambda: None,
                dict(status=s, mbps=2.4, max_pause_ms=2500 if s == 'stalls' else 120, bytes=8000000),
            )
            self.page.locator('#ob-video-run').click()
            expect(self.page.locator('#ob-video-verdict')).to_contain_text(phrase, timeout=8000)

        # Cancel a running video check
        self.stub.steps = 100
        self.stub.replies['check.video'] = lambda body: self.stub.job('check.video', lambda: None, None)

        def cancel_reply(body):
            for job in self.stub.state['jobs']:
                if job['id'] == body.get('job'):
                    job['state'] = 'cancelled'
            return dict(ok=True)
        self.stub.replies['cancel'] = cancel_reply
        self.page.locator('#ob-video-run').click()
        expect(self.page.locator('#ob-video-cancel')).to_be_visible()
        self.page.locator('#ob-video-cancel').click()
        expect(self.page.locator('#ob-video-verdict')).to_have_text('Check cancelled.', timeout=8000)
        self.assertIn('cancel', self.stub.actions())

        # Errors: not_running and shield_on
        for code, expected in (
            ('not_running', 'Connect first to check video'),
            ('shield_on', 'without exceptions for programs or sites'),
        ):
            self.stub.replies['check.video'] = dict(ok=False, code=code)
            self.page.locator('#ob-video-run').click()
            expect(self.page.locator('#ob-video-verdict')).to_contain_text(expected)

    def test_the_better_way_is_off_saved_at_once_and_shows_the_list_of_ways(self):
        from playwright.sync_api import expect
        shown = self.stub.state['first_way'] = dict(enabled=False, blocked=False, paused=None, usual='vpn', waiting=0, kept=[], items=[])

        def save(body):
            for name, field in (('first_way', 'enabled'), ('first_way_blocked', 'blocked')):
                shown[field] = body.get(name, shown[field])

        def keep(body):
            shown['items'] = [row for row in shown['items'] if row['site'] != body['site']]
            shown['kept'] = [body['site']] if body['keep'] else []
            return dict(ok=True, **shown)
        self.stub.replies.update({'save_options': lambda body: save(body) or dict(ok=True), 'first_way.keep': keep,
                                  'first_way.forget': lambda body: shown.update(items=[]) or dict(ok=True)})
        self.connect()
        self.open('routes')
        box = self.page.locator('#ob-first-way')
        expect(box.locator('#ob-first-way-on')).not_to_be_checked()
        expect(box.locator('#ob-first-way-more')).to_be_hidden()
        box.locator('#ob-first-way-on').check()
        expect(box.locator('#ob-first-way-state')).to_have_text('Nothing compared yet. Turn on the VPN and open any site.')
        self.assertEqual([{key: value for key, value in call.items() if key != 'csrf'} for call in self.stub.calls if call['action'] == 'save_options'],
                         [dict(action='save_options', first_way=True)])
        shown['items'] = [
            dict(site='shop.example', way='direct', direct=dict(ok=True, code=None, ms=120), vpn=dict(ok=True, code=None, ms=1640), at=1, left=9),
            dict(site='news.example', way='vpn', direct=dict(ok=False, code='site_unreachable', ms=8000), vpn=dict(ok=True, code=None, ms=300), at=1, left=9)]
        box.locator('#ob-first-way-blocked').check()
        rows = box.locator('#ob-first-way-list li')
        expect(rows).to_have_count(2)
        together = box.get_by_text('All addresses of one site go one way.')
        expect(together).to_be_visible()
        expect(rows.nth(0)).to_contain_text('Opens directly. Directly: 120 ms. VPN: 1,640 ms.')
        expect(rows.nth(1)).to_contain_text('Goes through the VPN. Directly: does not open. VPN: 300 ms.')
        self.assertTrue(shown['blocked'])
        if folder := os.environ.get('PROXY_WORKBENCH_TEST_PICTURES'):
            box.screenshot(path=os.path.join(folder, 'first-way.png'))
        rows.nth(0).get_by_role('button', name='Do not compare: shop.example').click()
        expect(rows.nth(1)).to_contain_text('Not compared. Follows your usual rules.')
        rows.nth(1).get_by_role('button', name='Compare again: shop.example').click()
        expect(rows).to_have_count(1)
        box.locator('#ob-first-way-forget').click()
        expect(rows).to_have_count(0)
        expect(together).to_be_hidden()
        # The form around it has not changed, so the state goes on filling it.
        self.assertFalse([call for call in self.stub.calls if call['action'] == 'start'])
        shown.update(paused='protected', usual='direct')
        box.locator('#ob-first-way-blocked').uncheck()
        expect(box.locator('#ob-first-way-state')).to_contain_text('Paused: sites stay in the VPN')
        expect(box.locator('#ob-first-way-blocked-box')).to_be_hidden()
        self.stub.replies['save_options'] = dict(ok=False, code='storage')
        box.locator('#ob-first-way-on').uncheck()
        expect(box.locator('#ob-first-way-message')).to_have_text('Could not save. Try again.')
        expect(box.locator('#ob-first-way-on')).to_be_checked()

    def test_network_modes_default_off_save_restore_and_suggestion(self):
        from playwright.sync_api import expect
        self.open('routes')
        self.page.locator('#ob-routes-more > summary').click()
        modes = self.page.locator('#ob-net-modes')
        expect(modes).to_be_visible()
        for ident in ('#ob-weak-link', '#ob-strict-network', '#ob-two-paths'):
            expect(self.page.locator(ident)).not_to_be_checked()
        expect(modes).to_contain_text('443 and 80')

        # Save all three enabled
        self.page.locator('#ob-weak-link').check()
        self.page.locator('#ob-strict-network').check()
        self.page.locator('#ob-two-paths').check()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_contain_text('Saved')
        saved = next(c for c in reversed(self.stub.calls) if c['action'] == 'save_options')
        self.assertTrue(saved['weak_link'])
        self.assertTrue(saved['strict_network'])
        self.assertTrue(saved['two_paths'])

        # Disable all three -> saved as all false
        self.page.locator('#ob-weak-link').uncheck()
        self.page.locator('#ob-strict-network').uncheck()
        self.page.locator('#ob-two-paths').uncheck()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_contain_text('Saved')
        restored = next(c for c in reversed(self.stub.calls) if c['action'] == 'save_options')
        self.assertFalse(restored['weak_link'])
        self.assertFalse(restored['strict_network'])
        self.assertFalse(restored['two_paths'])

        # Protection priority note when hide_address is on
        self.stub.state['options']['hide_address'] = True
        self.open('routes')
        self.page.locator('#ob-routes-more > summary').click()
        expect(self.page.locator('#ob-net-modes-note')).to_contain_text('take priority')

        # Saving while connected passes the three mode booleans via `start`
        self.stub.state['options']['hide_address'] = False
        self.connect()
        self.stub.calls.clear()
        self.page.reload()
        self.page.locator('#ob-routes-more > summary').wait_for(state='visible')
        self.page.locator('#ob-routes-more > summary').click()
        self.page.locator('#ob-weak-link').check()
        self.page.locator('#ob-two-paths').check()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_contain_text('Saved')
        started = next(c for c in reversed(self.stub.calls) if c['action'] == 'start')
        self.assertTrue(started['weak_link'])
        self.assertFalse(started['strict_network'])
        self.assertTrue(started['two_paths'])
        self.stub.state['options'].update(weak_link=False, strict_network=False, two_paths=False)

        # One-time suggestion: never auto-enables, dismiss persists across reload
        self.stub.replies['network.suggest'] = dict(
            ok=True, suggestion='weak_link',
            hourly=dict(normal=dict(probes=180, site_checks=12, sample_bytes=491520),
                        weak_link=dict(probes=40, site_checks=3, sample_bytes=122880)),
        )
        self.open()
        suggest = self.page.locator('#ob-net-suggest')
        expect(suggest).to_be_visible()
        expect(suggest).to_contain_text('180')
        expect(suggest).to_contain_text('40')
        self.assertFalse(self.stub.state['options']['weak_link'])
        self.page.locator('#ob-net-suggest-dismiss').click()
        expect(suggest).to_be_hidden()
        self.page.reload()
        self.page.locator('#ob-home').wait_for()
        self.page.wait_for_timeout(300)
        expect(suggest).to_be_hidden()

        # Accept saves without starting a connection
        accept_page = self._new_page('en-US')
        self.stub.calls.clear()
        self.open('', page=accept_page)
        expect(accept_page.locator('#ob-net-suggest')).to_be_visible()
        accept_page.locator('#ob-net-suggest-accept').click()
        expect(accept_page.locator('#ob-net-suggest')).to_contain_text('Saved')
        self.assertEqual(self.stub.state['options']['weak_link'], True)
        self.assertNotIn('start', self.stub.actions())
        self.assertNotIn('auto.start', self.stub.actions())

    def test_preconnect_conflicts_do_not_block_connect(self):
        from playwright.sync_api import expect
        self.stub.state['nodes'] = [node(1, name='One', country='DE', last=passed(40))]
        self.stub.replies['network.conflicts'] = dict(
            ok=True, code='other_vpn', name='WireGuard', proxy=False, next='vpn_settings',
        )
        self.open()
        banner = self.page.locator('#ob-net-conflict')
        expect(banner).to_be_visible()
        expect(banner).to_contain_text('WireGuard')
        expect(banner).to_contain_text('disconnect it in that app first')
        expect(self.page.locator('#ob-connect')).to_be_enabled()
        # Repair button opens the repair panel
        banner.locator('[data-ob-open="repair"]').click()
        expect(self.page.locator('#ob-repair')).to_be_visible()

        # Other proxy and unknown
        for reply, text in (
            (dict(ok=True, code='other_proxy', name=None, proxy=True, next='proxy_settings'), 'system proxy is already turned on'),
            (dict(ok=True, code='unknown', name=None, proxy=None, next='retry'), 'Could not check whether another VPN'),
        ):
            self.stub.replies['network.conflicts'] = reply
            self.open()
            self.page.locator('#ob-net-conflict-retry').click()
            expect(self.page.locator('#ob-net-conflict')).to_contain_text(text)

        # Clean state hides banner; connected state also hides banner
        self.stub.replies['network.conflicts'] = dict(ok=True, code=None, name=None, proxy=False, next=None)
        self.page.locator('#ob-net-conflict-retry').click()
        expect(self.page.locator('#ob-net-conflict')).to_be_hidden()

        self.stub.replies['network.conflicts'] = dict(ok=True, code='other_vpn', name='Tailscale', proxy=False, next='vpn_settings')
        self.connect()
        self.open()
        self.page.wait_for_timeout(200)
        expect(self.page.locator('#ob-net-conflict')).to_be_hidden()

    def test_network_mode_edit_cannot_undo_new_protection(self):
        from playwright.sync_api import expect
        self.open('routes')
        self.page.locator('#ob-routes-more > summary').click()
        self.page.locator('#ob-weak-link').check()
        self.stub.state['options'].update(hide_address=True, kill_switch=True)
        with self.page.expect_response(lambda r: r.url.endswith('/api/unblock')
                                       and r.request.post_data_json['action'] == 'state'):
            self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        self.page.locator('#ob-sets > summary').click()
        expect(self.page.locator('#ob-set-list input[value="video"]')).to_be_disabled()
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).not_to_be_empty()
        self.assertNotIn('save_options', self.stub.actions())
        expect(self.page.locator('#ob-hide')).to_be_checked()
        expect(self.page.locator('#ob-kill')).to_be_checked()

    def test_rejected_site_country_keeps_the_input_for_correction(self):
        from playwright.sync_api import expect
        self.stub.state['options'].update(site_countries={})
        self.stub.state['saved'] = dict(rules=dict(site_countries=[], programs=[]))
        self.stub.replies['save_options'] = dict(ok=False, code='invalid_domain')
        self.open('routes')
        field = self.page.locator('#ob-site-country-host')
        field.fill('192.0.2.1')
        self.page.locator('#ob-site-country-code').select_option('DE')
        self.page.locator('#ob-site-country-add').click()
        expect(self.page.locator('#ob-site-countries-message')).not_to_be_empty()
        self.assertEqual(field.input_value(), '192.0.2.1')

    def test_country_save_does_not_discard_pending_network_modes(self):
        from playwright.sync_api import expect
        self.stub.state['options'].update(site_countries={})
        self.stub.state['saved'] = dict(rules=dict(site_countries=[], programs=[]))

        def save(body):
            self.stub.state['options'].update({k: v for k, v in body.items() if k != 'action'})
            return dict(ok=True)

        self.stub.replies['save_options'] = save
        self.open('routes')
        self.page.locator('#ob-routes-more > summary').click()
        weak = self.page.locator('#ob-weak-link')
        weak.check()
        self.page.locator('#ob-site-country-host').fill('example.org')
        self.page.locator('#ob-site-country-code').select_option('DE')
        self.page.locator('#ob-site-country-add').click()
        expect(self.page.locator('#ob-site-countries-message')).to_contain_text('Saved')
        self.assertNotIn('weak_link', next(c for c in self.stub.calls if c['action'] == 'save_options'))
        self.assertTrue(weak.is_checked())
        self.page.locator('#ob-routes-save').click()
        expect(self.page.locator('#ob-routes-message')).to_contain_text('Saved')
        self.assertTrue(self.stub.state['options']['weak_link'])

    def test_slow_repair_keeps_its_one_use_review(self):
        from playwright.sync_api import expect

        def inspect(body):
            return self.stub.job('repair.inspect', lambda: self.stub.state['jobs'][-1].update(more=True))

        def answer(body):
            if not self.stub.state['jobs'][-1].pop('more', False):
                return dict(ok=True)
            return dict(ok=True, rows=[dict(kind='proxy', state='off', change='apply', id='item')],
                        confirm='review', antivirus=dict(advice='Review the file first.'))

        self.stub.steps = 1
        self.stub.replies.update({'repair.inspect': inspect, 'answer': answer})
        self.open('repair')
        self.page.locator('#ob-repair-inspect').click()
        expect(self.page.locator('#ob-repair-antivirus')).to_contain_text('Review the file first.')
        expect(self.page.locator('#ob-repair-inspect')).to_be_enabled()
        self.assertEqual(self.stub.actions().count('answer'), 1)
        expect(self.page.locator('#ob-repair-review')).to_be_visible()

    def test_unchecking_show_erases_observed_addresses(self):
        from playwright.sync_api import expect
        self.stub.replies['check.vpn'] = dict(
            ok=True, route='system', ipv4='different', ipv6='unknown', dns='different',
            certificate=dict(state='verified'), observed=dict(ipv4=['203.0.113.10']),
        )
        self.open('check')
        show = self.page.locator('#ob-vpn-check-show')
        show.check()
        self.page.locator('#ob-vpn-check-run').click()
        box = self.page.locator('#ob-vpn-check-observed')
        box.locator('summary').click()
        expect(box).to_contain_text('203.0.113.10')
        show.uncheck()
        self.assertTrue(box.is_hidden())
        self.assertNotIn('203.0.113.10', box.text_content())
        show.check()
        self.assertTrue(box.is_hidden())

    def test_unchecking_show_also_discards_a_late_private_answer(self):
        from playwright.sync_api import expect
        self.stub.steps = 1
        self.stub.replies['check.vpn'] = lambda body: self.stub.job(
            'check.vpn', lambda: self.stub.state['jobs'][-1].update(more=True))
        self.stub.replies['answer'] = dict(
            ok=True, route='system', ipv4='different', certificate=dict(state='verified'),
            observed=dict(ipv4=['203.0.113.10']),
        )
        self.open('check')
        self.page.evaluate("""() => {
          const send = window.fetch;
          window.fetch = async (path, opts) => {
            const response = await send(path, opts);
            if (path === '/api/unblock' && JSON.parse(opts.body).action === 'answer') {
              await new Promise(resolve => { window.releaseAnswer = resolve; });
            }
            return response;
          };
        }""")
        show = self.page.locator('#ob-vpn-check-show')
        show.check()
        with self.page.expect_response(lambda r: r.url.endswith('/api/unblock')
                                       and r.request.post_data_json['action'] == 'answer'):
            self.page.locator('#ob-vpn-check-run').click()
        show.uncheck()
        show.check()
        self.page.evaluate("window.releaseAnswer()")
        expect(self.page.locator('#ob-vpn-check-facts')).to_be_visible()
        self.assertTrue(self.page.locator('#ob-vpn-check-observed').is_hidden())
        self.assertNotIn('203.0.113.10', self.page.locator('#ob-vpn-check-card').text_content())

    def test_check_without_comparison_is_not_green(self):
        from playwright.sync_api import expect
        self.stub.replies['check.vpn'] = dict(
            ok=True, route='system', ipv4='observed', ipv6='unknown', dns='unknown',
            certificate=dict(state='verified'),
        )
        self.open('check')
        self.page.locator('#ob-vpn-check-run').click()
        expect(self.page.locator('#ob-vpn-check-facts')).to_be_visible()
        self.assertEqual(self.page.locator('#ob-vpn-check-verdict').get_attribute('data-tone'), 'warn')

    def test_check_can_cancel_before_the_service_wait_expires(self):
        from playwright.sync_api import expect
        self.stub.steps = 100
        self.stub.replies['check.vpn'] = lambda body: self.stub.job('check.vpn', lambda: None)
        self.open('check')
        self.page.locator('#ob-vpn-check-run').click()
        self.page.locator('#ob-vpn-check-cancel').click()
        expect(self.page.locator('#ob-vpn-check-run')).to_be_enabled()
        call = next(c for c in self.stub.calls if c['action'] == 'check.vpn')
        self.assertIs(call.get('async'), True)
        self.assertEqual(self.stub.actions().count('cancel'), 1)

    def test_video_released_when_service_loses_the_job(self):
        from playwright.sync_api import expect
        self.stub.replies['check.video'] = dict(ok=True, job='no-longer-in-history')
        self.open('check')
        run = self.page.locator('#ob-video-run')
        run.click()
        expect(self.page.locator('#ob-video-progress')).to_be_visible()
        expect(run).to_be_enabled()
        expect(self.page.locator('#ob-video-cancel')).to_be_hidden()

    def test_check_any_vpn_results_observed_and_errors(self):
        from playwright.sync_api import expect
        self.stub.replies['check.vpn'] = dict(
            ok=True, route='system', ipv4='different', ipv6='unknown', dns='different',
            certificate=dict(state='verified'),
            observed=dict(ipv4=['203.0.113.10'], ipv6=[], dns=['198.51.100.5']),
        )
        self.open('check')
        self.page.locator('#ob-vpn-check-show').check()
        self.page.locator('#ob-vpn-check-run').click()
        call = next(c for c in reversed(self.stub.calls) if c['action'] == 'check.vpn')
        self.assertIs(call['agree'], True)
        self.assertIs(call['show'], True)
        expect(self.page.locator('#ob-vpn-check-verdict')).to_contain_text('no certificate issues')
        expect(self.page.locator('#ob-vpn-check-facts')).to_contain_text('System route')
        expect(self.page.locator('#ob-vpn-check-facts')).to_contain_text('Passed normal checks')
        obs = self.page.locator('#ob-vpn-check-observed')
        expect(obs).to_be_visible()
        obs.locator('summary').click()
        expect(obs).to_contain_text('203.0.113.10')

        # Certificate warning with advice
        self.stub.replies['check.vpn'] = dict(
            ok=True, route='workbench', ipv4='same', ipv6='unknown', dns='different',
            certificate=dict(state='local_trust', advice='Confirm the issuer with your administrator.'),
        )
        self.page.locator('#ob-vpn-check-show').uncheck()
        self.page.locator('#ob-vpn-check-run').click()
        expect(self.page.locator('#ob-vpn-check-verdict')).to_contain_text('Possible leak or certificate issue')
        expect(self.page.locator('#ob-vpn-check-advice')).to_contain_text('Confirm the issuer')
        expect(self.page.locator('#ob-vpn-check-observed')).to_be_hidden()

        # Error handling
        self.stub.replies['check.vpn'] = dict(ok=False, code='address_visible')
        self.page.locator('#ob-vpn-check-run').click()
        expect(self.page.locator('#ob-vpn-check-verdict')).to_contain_text('Always hide my address')

    def test_ooni_link_is_click_only_and_validated(self):
        from playwright.sync_api import expect
        self.stub.replies['diagnose'] = lambda body: self.stub.job(
            'diagnose', lambda: None,
            dict(host='blocked.example', code='sni_blocked', confidence='high', evidence=[], advice=[],
                 ooni_url='https://explorer.ooni.org/search?test_name=web_connectivity&domain=blocked.example'),
        )
        self.open('why')
        self.page.locator('#ob-host').fill('blocked.example')
        self.page.locator('#ob-why-run').click()
        box = self.page.locator('#ob-why-ooni')
        expect(box).to_be_visible(timeout=8000)
        link = box.locator('a')
        expect(link).to_have_attribute('href', 'https://explorer.ooni.org/search?test_name=web_connectivity&domain=blocked.example')
        expect(link).to_have_attribute('target', '_blank')
        expect(link).to_have_attribute('rel', 'noopener noreferrer')
        expect(box).to_contain_text('explorer.ooni.org will see the domain blocked.example')

        # Reject unsafe/non-OONI URLs
        self.stub.replies['diagnose'] = lambda body: self.stub.job(
            'diagnose', lambda: None,
            dict(host='bad.example', code='sni_blocked', confidence='high', evidence=[], advice=[],
                 ooni_url='https://evil.example/search?domain=bad.example'),
        )
        self.page.locator('#ob-host').fill('bad.example')
        self.page.locator('#ob-why-run').click()
        expect(self.page.locator('#ob-why-result h3')).to_have_text('bad.example', timeout=8000)
        expect(box).to_be_hidden()

        # Hidden when site is ok
        self.stub.replies['diagnose'] = lambda body: self.stub.job(
            'diagnose', lambda: None,
            dict(host='open.example', code='ok', confidence='high', evidence=[], advice=[],
                 ooni_url='https://explorer.ooni.org/search?test_name=web_connectivity&domain=open.example'),
        )
        self.page.locator('#ob-host').fill('open.example')
        self.page.locator('#ob-why-run').click()
        expect(self.page.locator('#ob-why-result h3')).to_have_text('open.example', timeout=8000)
        expect(box).to_be_hidden()

    def test_antivirus_guidance_renders_in_repair_card(self):
        from playwright.sync_api import expect
        self.stub.replies['repair.inspect'] = dict(
            ok=True, rows=[dict(kind='proxy', state='off', detail=None, owner=None)],
            blocked=None, conflicts=0, confirm='',
            antivirus=dict(
                advice='Check this exact file SHA-256 against the official release.',
                products=[dict(name='Microsoft Defender', steps='Windows Security -> Protection history.')],
            ),
        )
        self.open('repair')
        self.page.locator('#ob-repair-inspect').click()
        av = self.page.locator('#ob-repair-antivirus')
        expect(av).to_be_visible()
        expect(av).to_contain_text('Microsoft Defender')
        expect(av).to_contain_text('Protection history')
        expect(av).to_contain_text('SHA-256')

        # Absent antivirus hides section
        self.stub.replies['repair.inspect'] = dict(
            ok=True, rows=[dict(kind='proxy', state='off', detail=None, owner=None)],
            blocked=None, conflicts=0, confirm='',
        )
        self.page.locator('#ob-repair-inspect').click()
        expect(av).to_be_hidden()

    def test_responsive_layout_themes_and_languages_no_overflow(self):
        from playwright.sync_api import expect
        self.connect()
        self.stub.replies['network.conflicts'] = dict(ok=True, code='other_vpn', name='WireGuard', proxy=True, next='vpn_settings')
        self.stub.replies['repair.inspect'] = dict(
            ok=True, rows=[dict(kind='proxy', state='off', detail=None, owner=None)],
            blocked=None, conflicts=0, confirm='',
            antivirus=dict(advice='Verify SHA-256 before allowing.', products=[dict(name='Avast', steps='Open Quarantine.')]),
        )
        self.stub.replies['diagnose'] = lambda body: self.stub.job(
            'diagnose', lambda: None,
            dict(host='blocked.example', code='sni_blocked', confidence='high', evidence=[], advice=[],
                 ooni_url='https://explorer.ooni.org/search?test_name=web_connectivity&domain=blocked.example'),
        )
        self.stub.replies['check.vpn'] = dict(
            ok=True, route='workbench', ipv4='different', ipv6='unknown', dns='different',
            certificate=dict(state='verified'),
        )
        for locale, theme, (width, height) in (
            ('en-US', 'dark', (1440, 900)),
            ('ru-RU', 'light', (1440, 900)),
            ('en-US', 'light', (390, 844)),
            ('ru-RU', 'dark', (390, 844)),
        ):
            with self.subTest(locale=locale, theme=theme, width=width):
                page = self._new_page(locale=locale, viewport=dict(width=width, height=height), theme=theme)
                self.open('check', page=page)
                page.locator('#ob-vpn-check-run').click()
                expect(page.locator('#ob-vpn-check-facts')).to_be_visible()
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                self.assertLessEqual(page.locator('#ob-panel').evaluate('el => el.scrollWidth - el.clientWidth'), 0)

                self.open('routes', page=page)
                page.locator('#ob-routes-more > summary').click()
                expect(page.locator('#ob-net-modes')).to_be_visible()
                self.assertLessEqual(page.locator('#ob-panel').evaluate('el => el.scrollWidth - el.clientWidth'), 0)

                self.open('repair', page=page)
                page.locator('#ob-repair-inspect').click()
                expect(page.locator('#ob-repair-antivirus')).to_be_visible()
                self.assertLessEqual(page.locator('#ob-panel').evaluate('el => el.scrollWidth - el.clientWidth'), 0)

                self.open('why', page=page)
                page.locator('#ob-host').fill('blocked.example')
                page.locator('#ob-why-run').click()
                expect(page.locator('#ob-why-ooni')).to_be_visible(timeout=8000)
                # Pre-existing #ob-why-run shimmer pseudo-element can transiently widen #ob-panel.scrollWidth.
                self.assertLessEqual(page.locator('#ob-why-ooni').evaluate('el => el.scrollWidth - el.clientWidth'), 0)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
