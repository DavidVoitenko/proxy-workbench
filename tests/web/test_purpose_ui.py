"""Playwright Chrome UI tests for purpose selector, faster server offer, trial call, and call apps."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock

from tests.unblock.servers import test_unblock_ui as base
from tests.support import web_support
from tests.support.offline_guard import offline_network


SERVER = dict(id='aaaaaaaaaaaaaaaa', name='Mine', kind='vless', source='personal', enabled=True, country='DE',
              last=dict(ok=True, latency_ms=90, code=None, at=1), subscription=None, group=None, checks=[])
OTHER = dict(SERVER, id='bbbbbbbbbbbbbbbb', name='Second')


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class PurposeUiTests(unittest.TestCase):
    shown = None
    route, last = base.Desktop.route, base.Desktop.last

    def setUp(self):
        from playwright.sync_api import sync_playwright
        from proxy_workbench.web.panels import OwnerPanelsMixin
        self.addCleanup(self.assertEqual, self.enterContext(offline_network()), [])
        self.enterContext(mock.patch.object(OwnerPanelsMixin, '_unblock_enabled', return_value=True))
        self.server = web_support.ServerFixture(Path(self.enterContext(tempfile.TemporaryDirectory())))
        self.addCleanup(self.server.close)
        self.url, self.stub = f'http://127.0.0.1:{self.server.server.server_port}/', base.Stub()
        self.addCleanup(self.assertEqual, self.stub.refused, [])
        chrome = self.enterContext(sync_playwright()).chromium.launch(channel='chrome', headless=True, args=[
            '--disable-background-networking', '--disable-sync', '--disable-component-update',
            '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', '--no-proxy-server'])
        self.addCleanup(chrome.close)
        context = chrome.new_context(locale='en-US', service_workers='block', reduced_motion='reduce')
        self.addCleanup(context.close)
        context.route('**/*', self.route)
        self.page, failures = context.new_page(), []
        self.page.set_default_timeout(40000)
        self.page.on('pageerror', lambda error: failures.append(str(error)))
        self.addCleanup(self.assertEqual, failures, [])

    def until(self, condition, limit=40):
        end = time.monotonic() + limit
        while not self.page.evaluate(condition):
            self.assertLess(time.monotonic(), end, condition)
            self.page.wait_for_timeout(100)

    def show(self, *, purpose=None, faster=None, test_call=None, lang='en', width=1440, theme='dark'):
        state = self.stub.state
        state['nodes'] = [dict(SERVER), dict(OTHER)]
        state['capabilities'] = dict(device=True)
        state['options'] = dict(allow_public=False, hide_address=False, kill_switch=False, device=True,
                                system_proxy=True, mode='all', country='')
        state['auto'] = dict(asked=True, running=False, steps=[], code=None, network=None,
                             installing=False, address_open=False)
        state['truth'] = dict(
            calls='pass', address=None, other_vpn=False, partly=False, sealed=False,
            purpose=purpose or dict(purpose='everything', matched=None, note=None, metered_skipped=False, faster_auto=False),
            faster=faster,
            test_call=test_call,
        )
        state['session'] = dict(
            running=True, phase='connected', mode='all', strategy='auto', code=None, reason=None, way='key',
            sites='connection', address_hidden=True, checks=[], device=True, domains=[], direct_domains=[],
            port=41234, system_proxy=True, system_proxy_wanted=True, system_proxy_holder=None, kill_switch=False,
            up=1000, down=2000, since=int(time.time()) - 65, stopping=False, selected=None,
            current=dict(id=SERVER['id'], name='Mine', latency_ms=90, tool=None, source='personal', country='DE'),
        )
        self.page.set_viewport_size(dict(width=width, height=1000 if width > 500 else 844))
        if self.shown != (lang, theme):
            self.page.goto('about:blank')
            self.page.add_init_script(
                f"try {{ localStorage.setItem('proxy-workbench-lang', '{lang}');"
                f" localStorage.setItem('proxy-workbench-theme', '{theme}'); }} catch {{}}"
            )
            self.page.goto(self.url + '#unblock')
            self.shown = (lang, theme)
        else:
            asked = len(self.stub.calls)
            self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            while not any(call['action'] == 'state' for call in self.stub.calls[asked:]):
                self.page.wait_for_timeout(50)
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
        self.until("document.querySelector('#ob-purpose-bar') !== null")
        self.page.wait_for_timeout(300)
        wide = self.page.evaluate('document.documentElement.scrollWidth - innerWidth')
        self.assertLessEqual(wide, 0, f'horizontal overflow at {lang} {width} {theme}')

    def test_purpose_selector_faster_bar_and_cards_en_ru_ar_themes(self):
        for lang in ('en', 'ru', 'ar'):
            for theme in ('dark', 'light'):
                for width in (1440, 390):
                    with self.subTest(lang=lang, theme=theme, width=width):
                        self.show(
                            purpose=dict(purpose='calls', matched=False, note='fallback', metered_skipped=False, faster_auto=False),
                            faster=dict(id=OTHER['id'], name='Second', current_kbps=1000, spare_kbps=10000, for_id=SERVER['id']),
                            lang=lang,
                            width=width,
                            theme=theme,
                        )
                        text = self.page.locator('#page-unblock').inner_text()
                        self.assertNotIn('purpose.', text)
                        self.assertTrue(self.page.locator('#ob-purpose-bar').is_visible())
                        self.assertTrue(self.page.locator('#ob-purpose-note').is_visible())
                        self.assertTrue(self.page.locator('#ob-faster-bar').is_visible())
                        faster_text = self.page.locator('#ob-faster-text').inner_text()
                        self.assertIn('Second', faster_text)
                        # Connected hero places purpose bar directly under #ob-place.
                        prev_id = self.page.evaluate("document.querySelector('#ob-purpose-bar').previousElementSibling?.id")
                        self.assertEqual(prev_id, 'ob-place')
                        if lang == 'ru':
                            self.assertIn('\u00a0Мбит\u2060/\u2060с', faster_text)
                        # Simple view hides both purpose bar and faster bar.
                        self.page.evaluate("document.querySelector('#page-unblock').classList.add('ob-simple')")
                        self.assertFalse(self.page.locator('#ob-purpose-bar').is_visible())
                        self.assertFalse(self.page.locator('#ob-faster-bar').is_visible())
                        self.page.evaluate("document.querySelector('#page-unblock').classList.remove('ob-simple')")

    def test_trial_call_call_apps_ru_units_and_missing_job_recovery(self):
        self.stub.replies['purpose.set'] = lambda body: {'ok': True, 'purpose': body.get('purpose')}
        self.stub.replies['purpose.apply'] = lambda body: self.stub.job('purpose.apply', lambda: None, result={'purpose': body.get('purpose'), 'matched': True})
        self.stub.replies['calls.apps'] = lambda body: {
            'ok': True,
            'services': [
                dict(id='telegram', name='Telegram', ports='UDP'),
                dict(id='whatsapp', name='WhatsApp', ports='UDP'),
                dict(id='discord', name='Discord', ports='UDP'),
                dict(id='zoom', name='Zoom', ports='UDP'),
            ],
        }
        self.stub.replies['calls.check'] = lambda body: self.stub.job('calls.check', lambda: None, result=dict(
            app=body.get('app', 'all'),
            ok=False,
            needs_device=True,
            apps=[
                dict(app='telegram', name='Telegram', ok=False, code='udp_blocked', udp_ms=None),
                dict(app='discord', name='Discord', ok=True, code=None, udp_ms=42),
            ],
            suggested=dict(id=OTHER['id'], name='Second', udp_ms=30),
        ))
        self.stub.replies['calls.trial'] = lambda body: self.stub.job('calls.trial', lambda: None, result=dict(
            ok=True, verdict='rough', mode='fallback_short', inbound_blocked=True, fallback_used=True,
            loss_pct=3.0, delay_ms=80.0, jitter_ms=15.0, spread_ms=35.0, bytes_total=128000,
            offer_other=True, real_call_tried=False, honest_note='no_real_call',
        ))
        self.stub.replies['faster.dismiss'] = lambda body: {'ok': True}

        self.show(faster=dict(id=OTHER['id'], name='Second', current_kbps=1000, spare_kbps=10000, for_id=SERVER['id']), lang='ru', theme='dark')
        # Switch purpose
        self.page.locator('#ob-purpose-group [data-purpose="games"]').click()
        self.page.wait_for_timeout(300)
        self.assertIn('purpose.set', self.stub.actions())
        # Dismiss faster offer
        self.page.locator('#ob-faster-dismiss').click()
        self.page.wait_for_timeout(300)
        self.assertIn('faster.dismiss', self.stub.actions())
        # Open Speed and cleanliness panel and run both cards
        self.page.locator('#ob-check-open').click()
        self.page.wait_for_timeout(300)
        self.assertIn('calls.apps', self.stub.actions())
        self.page.locator('#ob-trial-call-run').click()
        self.until("document.querySelector('#ob-trial-call-verdict').textContent.includes('перебоями')")
        self.assertTrue(self.page.locator('#ob-trial-call-other').is_visible())
        self.assertIn('не проверялся', self.page.locator('#ob-trial-call-note').inner_text())
        facts_html = self.page.locator('#ob-trial-call-facts').inner_html()
        self.assertIn('<bdi>', facts_html)
        self.assertIn('мс', facts_html)
        self.page.locator('#ob-call-apps-run').click()
        self.until("document.querySelector('#ob-call-apps-list').children.length === 2")
        self.assertTrue(self.page.locator('#ob-call-apps-switch').is_visible())
        self.assertTrue(self.page.locator('#ob-call-apps-device').is_visible())

        # Missing-job recovery: return a ghost job id that never appears in state.jobs.
        self.stub.replies['calls.trial'] = lambda body: {'ok': True, 'job': 'ghost-job-id'}
        self.page.locator('#ob-trial-call-run').click()
        self.until("document.querySelector('#ob-trial-call-run').disabled === false", limit=10)
        self.assertIn('Не удалось', self.page.locator('#ob-trial-call-verdict').inner_text())


if __name__ == '__main__':
    unittest.main()
