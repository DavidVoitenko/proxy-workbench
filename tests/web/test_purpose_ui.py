"""What for, the faster server, the trial call and the apps for calls in the window, against a stub of the service."""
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

    def show(self, *, purpose=None, faster=None, test_call=None, connected=True, lang='en', width=1440, theme='dark'):
        state = self.stub.state
        state['nodes'] = [dict(SERVER), dict(OTHER)]
        state['capabilities'] = dict(device=True)
        state['options'] = dict(allow_public=False, hide_address=False, kill_switch=False, device=True,
                                system_proxy=True, mode='all', country='')
        state['auto'] = dict(asked=True, running=False, steps=[], code=None, network=None,
                             installing=False, address_open=False)
        state['truth'] = dict(
            calls='pass', address=None, other_vpn=False, partly=False, sealed=False, faster=faster, test_call=test_call,
            purpose=dict(dict(purpose='everything', busy=False, matched=None, note=None, numbers=None, faster_auto=False), **purpose or {}))
        state['session'] = dict(
            running=connected, phase='connected' if connected else 'stopped', mode='all', strategy='auto', code=None, reason=None,
            way='key' if connected else None, sites='connection', address_hidden=True, checks=[], device=True, domains=[], direct_domains=[],
            port=41234, system_proxy=True, system_proxy_wanted=True, system_proxy_holder=None, kill_switch=False,
            up=1000, down=2000, since=int(time.time()) - 65, stopping=False, selected=None,
            current=dict(id=SERVER['id'], name='Mine', latency_ms=90, tool=None, source='personal', country='DE') if connected else None)
        self.page.set_viewport_size(dict(width=width, height=1000 if width > 500 else 844))
        if self.shown != (lang, theme):
            self.page.goto('about:blank')
            self.page.add_init_script(
                f"try {{ localStorage.setItem('proxy-workbench-lang', '{lang}');"
                f" localStorage.setItem('proxy-workbench-theme', '{theme}'); }} catch {{}}")
            self.page.goto(self.url + '#unblock')
            self.shown = (lang, theme)
        else:
            self.again()
        self.until("document.querySelector('#ob-hero').dataset.phase !== 'loading'")
        self.until("document.querySelector('#ob-purpose-bar')?.getClientRects().length > 0")
        self.page.wait_for_timeout(300)
        wide = self.page.evaluate('document.documentElement.scrollWidth - innerWidth')
        self.assertLessEqual(wide, 0, f'horizontal overflow at {lang} {width} {theme}')

    def again(self):
        """The page asks for the state once more."""
        asked = len(self.stub.calls)
        self.page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
        while not any(call['action'] == 'state' for call in self.stub.calls[asked:]):
            self.page.wait_for_timeout(50)
        self.page.wait_for_timeout(200)

    def text(self, name):
        return self.page.locator('#ob-' + name).inner_text().strip()

    def sent(self, action):
        return [{key: value for key, value in call.items() if key != 'action'} for call in self.stub.calls if call['action'] == action]

    def picture(self, name):
        if folder := os.environ.get('PWB_SHOTS'):
            self.page.screenshot(path=str(Path(folder) / f'{name}.png'))

    def test_the_lines_under_the_country(self):
        offer = dict(id=OTHER['id'], name='Second', current_kbps=900, spare_kbps=12400)
        for lang in ('en', 'ru', 'ar'):
            for theme in ('dark', 'light'):
                for width in (1280, 390):
                    with self.subTest(lang=lang, theme=theme, width=width):
                        self.show(purpose=dict(purpose='calls', matched=True, numbers=dict(udp_ms=48, spread_ms=9, loss_pct=0)),
                                  faster=offer, lang=lang, width=width, theme=theme)
                        self.assertEqual(self.page.evaluate("document.querySelector('#ob-purpose-bar').previousElementSibling.id"), 'ob-place')
                        self.assertNotIn('purpose.', self.page.locator('#page-unblock').inner_text())
                        self.assertIn('Second', self.text('faster-text'))
                        if lang == 'ru':
                            self.assertEqual(self.text('purpose-note'), 'Сервер подходит: задержка 48 мс, потерь нет.')
                            self.assertIn('12\u00a0Мбит\u2060/\u2060с вместо 0,9', self.page.locator('#ob-faster-text').text_content())
                        for button in self.page.locator('#ob-purpose-group button, #ob-faster-bar button').all():
                            box = button.bounding_box()
                            self.assertTrue(box and box['x'] >= 0 and box['x'] + box['width'] <= width, (lang, width, box))
                        self.picture(f'{lang}-{width}-{theme}-main')
                        self.page.locator('#ob-purpose-bar').scroll_into_view_if_needed()
                        self.page.evaluate("document.querySelector('#ob-purpose-bar').scrollIntoView({block: 'center'})")
                        self.picture(f'{lang}-{width}-{theme}-lines')
        # The simple view has one button and nothing to choose.
        self.page.evaluate("document.querySelector('#page-unblock').classList.add('ob-simple')")
        self.assertEqual([self.page.locator(name).is_visible() for name in ('#ob-purpose-bar', '#ob-faster-bar')], [False, False])

    def test_what_the_line_says(self):
        rows = (
            (dict(), True, ''),
            (dict(purpose='calls'), False, 'pick a server after you connect'),
            (dict(purpose='calls', busy=True), True, 'ten short questions'),
            (dict(purpose='video', busy=True), True, 'up to 1 MB'),
            (dict(purpose='video', matched=True, numbers=dict(kbps=12345)), True, 'suits: 12\u00a0Mbit\u2060/\u2060s'),
            (dict(purpose='games', matched=True, numbers=dict(udp_ms=48, loss_pct=4)), True, '48 ms delay, 4% lost'),
            (dict(purpose='ai', matched=True, numbers=dict(opened=3, asked=6)), True, '3 of 6'),
            (dict(purpose='calls', matched=False, note='fallback'), True, 'stays as it was'),
            (dict(purpose='calls', matched=False, note='another'), True, 'stopped answering'),
            (dict(purpose='calls', note='held'), True, 'keeps it'),
            (dict(purpose='video', note='metered'), True, 'counts traffic'),
            (dict(purpose='calls', note='listed'), True, 'not only sites from a list'),
            (dict(purpose='calls', note='talking'), True, 'does not change now'),
            (dict(purpose='calls', note='of a later version'), True, ''))
        for row, connected, text in rows:
            with self.subTest(row):
                self.show(purpose=row, connected=connected)
                found = self.page.locator('#ob-purpose-note')
                self.assertEqual(found.is_visible(), bool(text))
                self.assertIn(text, found.text_content())
                self.assertEqual(self.page.locator('#ob-purpose-group [aria-checked="true"]').get_attribute('data-purpose'), row.get('purpose', 'everything'))
        for lang, width, theme in (('ru', 1280, 'light'), ('ru', 390, 'dark'), ('ar', 390, 'light')):
            self.show(purpose=dict(purpose='calls'), connected=False, lang=lang, width=width, theme=theme)
            self.assertEqual(self.page.evaluate("document.querySelector('#ob-purpose-bar').previousElementSibling.id"), 'ob-tile-country')
            self.page.evaluate("document.querySelector('#ob-purpose-bar').scrollIntoView({block: 'center'})")
            self.picture(f'{lang}-{width}-{theme}-before')

    def test_a_choice_by_mouse_and_by_keys(self):
        self.stub.replies['purpose.apply'] = lambda body: self.stub.job('purpose.apply', lambda: self.stub.state['truth']['purpose'].update(
            purpose=body['purpose'], matched=True, numbers=dict(udp_ms=40, loss_pct=0)), result={})
        self.show()
        self.page.locator('[data-purpose="games"]').click()
        self.until("document.querySelector('[data-purpose=\"games\"]').ariaChecked === 'true'")
        self.assertEqual(self.sent('purpose.apply'), [dict(purpose='games')])
        self.until("!document.querySelector('[data-purpose=\"games\"]').disabled")
        # One stop of Tab, arrows inside, and Enter chooses.
        self.assertEqual(self.page.locator('#ob-purpose-group [tabindex="0"]').count(), 1)
        self.page.locator('[data-purpose="games"]').focus()
        self.page.keyboard.press('ArrowLeft')
        self.assertEqual(self.page.evaluate('document.activeElement.dataset.purpose'), 'calls')
        self.assertEqual(len(self.sent('purpose.apply')), 1, 'a look is no choice: each one costs a comparison')
        self.page.keyboard.press('Enter')
        self.until("document.querySelector('[data-purpose=\"calls\"]').ariaChecked === 'true'")
        self.assertEqual(self.sent('purpose.apply')[1:], [dict(purpose='calls')])

    def test_a_faster_server(self):
        self.stub.replies['faster.dismiss'] = lambda body: (self.stub.state['truth'].update(faster=None), dict(ok=True))[1]
        self.stub.replies['faster.switch'] = lambda body: self.stub.job(
            'faster.switch', lambda: self.stub.state['truth'].update(faster=None), code='no_working_node')
        self.stub.replies['faster.auto'] = lambda body: dict(ok=True)
        offer = dict(id=OTHER['id'], name=base.HOSTILE, current_kbps=900, spare_kbps=3100)
        self.show(faster=offer, width=390)
        self.assertIn('3.1\u00a0Mbit\u2060/\u2060s instead of 0.9', self.page.locator('#ob-faster-text').text_content())
        self.assertIsNone(self.page.evaluate('window.pwned ?? null'))
        self.page.locator('#ob-faster-dismiss').click()
        self.until("document.querySelector('#ob-faster-bar').hidden")
        self.assertEqual((self.sent('faster.dismiss'), self.sent('faster.switch')), ([{}], []))
        self.show(faster=offer)
        self.page.locator('#ob-faster-switch').click()
        self.until("document.querySelector('#ob-faster-text').textContent.includes('does not work any more')")
        self.assertFalse(self.page.locator('#ob-faster-switch').is_visible())
        self.page.locator('#ob-faster-dismiss').click()
        self.until("document.querySelector('#ob-faster-bar').hidden")
        self.page.locator('#ob-check-open').click()
        self.assertFalse(self.page.locator('#ob-faster-auto').is_checked(), 'off until the person turns it on')
        self.page.locator('#ob-faster-auto').click()
        self.until("true")
        self.assertEqual(self.sent('faster.auto'), [dict(enabled=True)])

    def test_the_trial_call(self):
        numbers = dict(loss_pct=3.2, delay_ms=82.4, jitter_ms=7.1, spread_ms=20, bytes_total=460000, offer_other=True, closed=False, real_call_tried=False)
        found = []
        self.stub.replies['calls.trial'] = lambda body: self.stub.job(
            'calls.trial', lambda: self.stub.state['truth'].update(test_call=found[0]), result={})
        self.stub.replies['calls.server'] = lambda body: self.stub.job('calls.server', lambda: self.stub.state['truth'].update(test_call=None), result=dict(id='x'))
        for lang in ('ru', 'ar'):
            for theme in ('dark', 'light'):
                for width in (1280, 390):
                    with self.subTest(lang=lang, theme=theme, width=width):
                        found[:] = [dict(numbers, verdict='rough', mode='two_servers')]
                        self.show(lang=lang, theme=theme, width=width)
                        if not self.page.locator('#ob-trial-call-run').is_visible():
                            self.page.locator('#ob-check-open').click()
                        self.page.locator('#ob-trial-call-run').click()
                        self.until("document.querySelector('#ob-trial-call-verdict').dataset.tone === 'warn'")
                        self.page.evaluate("document.querySelector('#ob-trial-call-details').open = true")
                        self.page.evaluate("document.querySelector('#ob-trial-call-card').scrollIntoView({block: 'start'})")
                        self.page.wait_for_timeout(200)
                        self.picture(f'{lang}-{width}-{theme}-trial')
                        if lang == 'ru':
                            self.assertEqual(self.text('trial-call-verdict'), 'Голос с перебоями')
                            self.assertIn('Настоящий звонок с вашим аккаунтом программа не пробовала', self.text('trial-call-note'))
                            self.assertEqual(self.page.locator('#ob-trial-call-facts dd').all_inner_texts(),
                                             ['3,2%', '82 мс', '7 мс', 'за другим сервером', '0,5 МБ'])
                        self.assertEqual(self.sent('calls.trial')[-1], {})
        self.show(lang='ru', theme='light', test_call=dict(numbers, verdict='rough', mode='two_servers'))
        if not self.page.locator('#ob-trial-call-run').is_visible():
            self.page.locator('#ob-check-open').click()
        for row, tone, texts in (
                (dict(numbers, verdict='clean', mode='one_server', offer_other=False), 'good', ('Голос пройдёт чисто', 'за тем же сервером')),
                (dict(numbers, verdict='clean', mode='short', closed=True, jitter_ms=None, offer_other=False), 'good', ('никого не пускает снаружи', 'общедоступный сервер')),
                (dict(numbers, verdict='broken', mode='short', loss_pct=100, delay_ms=None, jitter_ms=None), 'bad', ('Голос не пройдёт', 'не пропускает данные звонков (UDP)'))):
            self.stub.state['truth']['test_call'] = row
            self.again()
            card = self.page.locator('#ob-trial-call-card')
            self.assertEqual(self.page.locator('#ob-trial-call-verdict').get_attribute('data-tone'), tone)
            for text in texts:
                self.assertIn(text, card.text_content())
            self.assertNotIn('NaN', card.text_content())
            self.assertEqual(self.page.locator('#ob-trial-call-other').is_visible(), row['offer_other'])
        self.page.locator('#ob-trial-call-other').click()
        self.until("document.querySelector('#ob-trial-call-verdict').textContent.includes('Теперь работает другой сервер')")

    def test_a_trial_call_that_does_not_work(self):
        self.show()
        self.page.locator('#ob-check-open').click()
        for code, text in (('not_running', 'Connect first'), ('invalid_mode', 'not only sites from a list'), ('busy', 'Another check is running'),
                           ('controller_failed', 'It did not work')):
            self.stub.replies['calls.trial'] = lambda body, code=code: dict(ok=False, code=code)
            self.page.locator('#ob-trial-call-run').click()
            self.until(f"document.querySelector('#ob-trial-call-verdict').textContent.includes({text!r})")
        self.stub.replies['calls.trial'] = lambda body: dict(ok=True, job='nobody knows it')
        self.page.locator('#ob-trial-call-run').click()
        self.until("document.querySelector('#ob-trial-call-verdict').textContent.includes('It did not work')")
        self.assertTrue(self.page.locator('#ob-trial-call-run').is_enabled())
        # The button stops a check that runs, also after the page was opened anew.
        self.stub.state['jobs'].append(dict(id='old', action='calls.trial', done=40, total=100, state='running', code=None, result=None))
        self.stub.steps, before = 10 ** 9, self.stub.steps
        self.stub.finish['old'] = (lambda: None, None, 'cancelled')
        self.again()
        self.assertTrue(self.page.locator('#ob-trial-call-progress').is_visible())
        self.stub.replies['cancel'] = lambda body: dict(ok=True)
        self.page.locator('#ob-trial-call-cancel').click()
        self.page.wait_for_timeout(300)
        self.assertEqual(self.sent('cancel'), [dict(job='old')])
        self.stub.steps = before

    def test_faster_offer_stays_hidden_when_paused_or_stopped(self):
        faster = dict(name='Helsinki Core', spare_kbps=14200, current_kbps=3100)
        self.show(connected=True, faster=faster)
        self.assertTrue(self.page.locator('#ob-faster-bar').is_visible())
        self.show(connected=False, faster=faster)
        self.assertFalse(self.page.locator('#ob-faster-bar').is_visible())
        self.stub.state['session'].update(running=True, phase='paused', sites='direct')
        self.again()
        self.until("document.querySelector('#ob-hero').dataset.phase === 'paused'")
        self.assertFalse(self.page.locator('#ob-faster-bar').is_visible())

    def test_the_apps_for_calls(self):
        def answer(ok, **more):
            return dict(ok=ok, changed=False, needs_device=False, suggested=None, apps=[
                dict(app='telegram', name='Telegram', ok=ok, code=None if ok else 'udp_blocked', udp_ms=42 if ok else None),
                dict(app='zoom', name='Zoom', ok=ok, code=None if ok else 'site_unreachable', udp_ms=42 if ok else None)], **more)
        replies = [answer(True)]
        self.stub.replies['calls.check'] = lambda body: self.stub.job('calls.check', lambda: None, result=replies[0])
        for lang, theme, width in (('ru', 'light', 390), ('ru', 'dark', 1280), ('ar', 'light', 1280), ('ar', 'dark', 390)):
            self.show(lang=lang, theme=theme, width=width)
            self.page.locator('#ob-check-open').click()
            replies[0] = answer(False) | dict(needs_device=True, suggested=dict(id=OTHER['id'], name='Second', udp_ms=30))
            self.page.locator('#ob-call-apps-run').click()
            self.until("document.querySelector('#ob-call-apps-list').children.length === 2")
            self.page.evaluate("document.querySelector('#ob-call-apps-card').scrollIntoView({block: 'start'})")
            self.page.wait_for_timeout(200)
            self.picture(f'{lang}-{width}-{theme}-apps')
            if lang == 'ru':
                self.assertEqual(self.page.locator('#ob-call-apps-list small').all_inner_texts(), ['данные звонков не проходят', 'нет ответа'])
                self.assertEqual(self.text('call-apps-switch'), 'Перейти на Second')
        self.show()
        self.page.locator('#ob-check-open').click()
        replies[0] = answer(True)
        self.page.locator('[data-app="zoom"]').click()
        self.page.locator('#ob-call-apps-run').click()
        self.until("document.querySelector('#ob-call-apps-status').dataset.tone === 'good'")
        self.assertEqual(self.sent('calls.check')[-1], dict(app='zoom'))
        self.assertIn('answers, 42', self.page.locator('#ob-call-apps-list').inner_text())
        self.assertFalse(self.page.locator('#ob-call-apps-switch').is_visible())
        replies[0] = answer(False) | dict(suggested=dict(id=OTHER['id'], name='Second', udp_ms=30))
        self.page.locator('#ob-call-apps-run').click()
        self.page.locator('#ob-call-apps-switch').click()
        self.until("document.querySelector('#ob-call-apps-status').dataset.tone === 'warn'")
        self.assertEqual(self.sent('calls.check')[-1], dict(app='zoom', switch=True))


if __name__ == '__main__':
    unittest.main()
