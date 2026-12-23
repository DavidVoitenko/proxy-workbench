"""Bounded verification of an interrupted Webshare move in the loopback owner panel."""
from dataclasses import replace
import json
import os
import threading
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.providers import allowlist_desktop as panel
from tests.proxies.providers import test_allowlist_desktop185 as recovery
from tests.project import test_allowlist_poll193 as poll
from tests.proxies.providers import test_provider_bind178 as desktop, test_provider_ip175 as home
from tests.project.test_allowlist211 import VERIFY


class RetryPanel(recovery.Interrupted, unittest.TestCase):
    setUp = desktop.BindingTests.setUp
    invoke = home.HomeTests.invoke

    def start_over(self):
        self.interrupt()
        self.restart()
        self.sleeps.clear()
        self.body.update(retry_reads=2, interval=60)

    def verify(self):
        with patch.object(panel._DesktopPlan, 'wait_retry', side_effect=self.wait):
            self.assertEqual(self.post(self.body), dict(started=True))
            self.service.worker.join(5)
            self.assertFalse(self.service.worker.is_alive())
        return self.post()

    def test_limits_and_opt_in_before_any_request(self):
        for bad in (0, 10, None, True, '2', 1.1, {}):
            self.post(dict(self.preview, verify_on_poll=True, retry_reads=bad), 400)
        self.post(dict(self.preview, retry_reads=2), 400)
        self.assertFalse(self.requests)
        self.start_over()
        for bad in (0, 10, None, True, '2', 2.5):
            self.post(dict(self.body, retry_reads=bad), 400)
        for bad in (59, 86401, None, False, '60', 60.5):
            self.post(dict(self.body, interval=bad), 400)
        for field in ('interval', 'retry_reads', 'confirm', 'scope', 'removal'):
            self.post({k: v for k, v in self.body.items() if k != field}, 400)
        for key in ('apply', 'verify_on_poll', 'key'):
            self.post(dict(self.body, **{key: True}), 400)
        self.assertEqual(self.post(dict(self.body, removal='0' * 64))['error'], 'state_changed')
        self.assertFalse(self.requests)

    def test_partial_read_restarts_from_beginning_then_settles_once(self):
        self.start_over()

        def drop(request):
            if len(self.requests) in (7, 11):
                raise httpx.ReadTimeout('vendor-secret')

        self.before = drop
        self.after = lambda: self.assertEqual(self.state.read_bytes(), self.pending)
        result = self.verify()
        self.assertEqual(self.requests, VERIFY + VERIFY[:4] + VERIFY)
        self.assertEqual(self.sleeps, [60, 60])
        self.assertEqual((result['state'], result['remaining'], result['record']), ('verified', 1, '77'))
        self.assertEqual((result['read_attempts'], result['read_limit']), (3, 3))
        self.assertFalse(result['running'])
        self.assertEqual(json.loads(self.state.read_bytes())['ids'], [42, 77])
        self.assertEqual(self.post(self.body)['error'], 'no_pending_removal')
        self.assertEqual(self.post(self.preview)['phrases'], home.RESUME.splitlines())

    def test_exhaustion_drift_and_rate_limit_keep_pending(self):
        self.start_over()

        def drop(request):
            raise httpx.RemoteProtocolError('vendor-secret')

        self.before = drop
        result = self.verify()
        self.assertEqual((result['error'], result['read_attempts']), ('unavailable', 3))
        self.assertEqual(self.requests, VERIFY[:1] * 3)
        self.assertEqual(self.sleeps, [60, 60])
        self.before = lambda request: None
        with patch.dict(self.plan, monthly_price=10):
            self.assertEqual(self.verify()['error'], 'cost_unconfirmed')
        self.current = home.OLD
        self.assertEqual(self.verify()['error'], 'authorization_changed')
        self.assertEqual(self.sleeps, [60, 60])
        self.assertEqual(self.state.read_bytes(), self.pending)
        self.current = home.NEW
        self.requests.clear()

        def rate(request):
            if len(self.requests) == 1:
                raise httpx.ConnectError('vendor-secret')
            return httpx.Response(429, headers={'Retry-After': '900'})

        self.before = rate
        self.assertEqual(self.verify()['wait_seconds'], 900)
        self.restart()
        self.now += 60
        with patch.object(self.vault, 'get', side_effect=AssertionError):
            self.assertEqual(self.post(self.body)['wait_seconds'], 840)
            self.assertNotIn('removal', self.post())
        self.assertEqual(self.requests, VERIFY[:1] * 2)

    def test_change_of_credential_during_wait_stops_before_next_request(self):
        self.start_over()

        def drop(request):
            raise httpx.ReadError('vendor-secret')

        def rotate():
            ref = panel._connected(self.server.app.personal)
            token = self.vault.get(ref)
            self.vault.stage(ref, replace(token, revision=token.revision + 1))
            self.vault.mark_ready(ref)

        self.before, self.after = drop, rotate
        self.assertEqual(self.verify()['error'], 'account_unavailable')
        self.assertEqual(self.requests, VERIFY[:1])
        self.assertEqual(self.state.read_bytes(), self.pending)

    def test_close_interrupts_wait_and_does_not_restart_automatically(self):
        self.start_over()
        waiting = threading.Event()

        def drop(request):
            waiting.set()
            raise httpx.ReadError('vendor-secret')

        self.before = drop
        self.assertTrue(self.post(self.body)['started'])
        self.assertTrue(waiting.wait(5))
        self.assertEqual(self.post(self.body)['error'], 'busy')
        worker = self.service.worker
        self.restart()
        self.assertFalse(worker.is_alive())
        self.assertIn('removal', self.post())
        self.assertFalse(self.post()['running'])
        self.assertEqual(self.requests, VERIFY[:1])
        self.assertEqual(self.state.read_bytes(), self.pending)

    def test_resume_cli_count_with_matching_retry_settings_and_fresh_consent(self):
        phrase = home.APPROVE.rstrip() + ' STABLE 3 RESUME 0 VERIFY'
        result = self.invoke('--stable-polls=3', '--resume-polls', '--verify-on-poll', '--retry-reads=2',
                             phrase=phrase, checks=2)
        self.assertEqual(result[1]['matches'], 2)
        self.now += 60
        self.assertEqual(self.post()['saved_polls']['retries'], 2)
        options = dict(self.preview, stable_polls=3, resume_polls=True, verify_on_poll=True)
        with patch.object(self.vault, 'get', side_effect=AssertionError):
            self.assertEqual(self.post(options)['error'], 'poll_settings_changed')
            self.assertEqual(self.post(dict(options, retry_reads=3))['error'], 'poll_settings_changed')
        options['retry_reads'] = 2

        def approve():
            data = self.post(options)
            expected = phrase.replace('RESUME 0', 'RESUME 2') + ' RETRY 2'
            self.assertEqual(data['phrases'], expected.splitlines())
            return dict(action='apply', ticket=data['ticket'], ips=data['phrases'][0],
                        maintain=data['phrases'][1], confirm=True)

        body = approve()
        self.post(dict(body, retry_reads=2), 400)
        self.assertEqual(self.post(dict(body, maintain=body['maintain'][:-8]))['error'], 'cancelled')
        self.assertEqual(self.post(body)['error'], 'review_expired')
        self.assertFalse(self.writes)

        def drop(request):
            if request.method == 'DELETE':
                self.rows.pop(1)
                raise httpx.ReadTimeout('vendor-secret')
            if home.REMOVE in self.requests and len(self.requests) == self.requests.index(home.REMOVE) + 4:
                raise httpx.ReadError('vendor-secret')

        self.before = drop
        self.after = lambda: self.post(dict(action='pause', scope=self.scope, confirm=True)) if (
            self.post()['state'] == 'verified') else None
        result = self.complete(approve())
        self.assertEqual((result['read_attempts'], result['remaining']), (2, 1))
        self.assertEqual(self.requests[self.requests.index(home.REMOVE)+1:], VERIFY[:3] + VERIFY)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'opt-in Desktop browser test')
class RetryBrowser(poll.LostRemoval, unittest.TestCase):
    def test_pause_after_restart_then_verify_without_monitoring(self):
        from playwright.sync_api import expect
        from proxy_workbench.web.app import App
        from tests.proxies.checks import test_personal_browser as browser

        browser.PersonalBrowser.setUp(self)
        desktop.configure(self)
        area = self.page.locator('#personal-providers')

        def open_panel():
            area.get_by_role('button', name='Providers · Webshare').click()
            area.get_by_role('button', name='Webshare home IP authorization').click()

        open_panel()
        retries = area.get_by_label('Extra verification attempts')
        expect(retries).to_be_disabled()
        area.get_by_label('Seconds between checks').fill('60')
        automatic = area.get_by_role('checkbox', name='Verify interrupted move')
        automatic.check()
        retries.select_option('2')
        area.get_by_role('button', name='Check with Webshare').click()
        expect(area).to_contain_text('Up to 3 read-only attempts per interrupted move, 60 s apart.')
        start = area.get_by_role('button', name='Start approved moves')
        expect(start).to_be_disabled()
        retries.select_option('1')
        expect(start).to_have_count(0)
        automatic.uncheck()
        expect(retries).to_have_value('0')
        area.get_by_role('button', name='Check with Webshare').click()
        for line in home.APPROVE.splitlines():
            area.get_by_label(line, exact=True).fill(line)
        self.before = self.lose_reply
        self.server.app.home_maintenance.preview[1].stop.wait = self.wait
        start.click()
        verify = area.get_by_role('button', name='Verify interrupted move')
        expect(verify).to_be_visible()
        url = self.page.url
        self.page.goto('about:blank')
        self.server.app.close()
        self.server.server.app = App(self.home, execute_jobs=False)
        self.server.app._gui_port = self.server.server.server_port
        self.server.app.personal._factory = lambda: self.vault
        self.server.app.personal.schedule.background = False
        self.server.app.personal.sync.start()
        self.requests.clear()
        self.page.goto(url)
        open_panel()
        expect(retries).to_have_value('0')
        interval = area.get_by_label('Seconds between verification attempts')
        expect(interval).to_be_disabled()
        retries.select_option('2')
        interval.fill('60')
        questions = []
        self.page.once('dialog', lambda d: (questions.append(d.message), d.dismiss()))
        verify.click()
        self.assertIn('Up to 3 read-only attempts per interrupted move, 60 s apart.', questions[0])
        self.assertFalse(self.requests)

        def drop(request):
            if len(self.requests) == 1:
                raise httpx.ReadError('vendor-secret')

        self.before = drop
        self.page.once('dialog', lambda d: d.accept())
        verify.click()
        expect(area).to_contain_text('Waiting 60 s before checking again.', timeout=9000)
        expect(area).to_contain_text('Verification attempt · 1 of 3')
        area.get_by_role('button', name='Stop verification').click()
        expect(verify).to_be_visible(timeout=9000)
        expect(retries).to_have_value('0')
        self.assertEqual(self.requests, VERIFY[:1])
        retries.select_option('1')
        interval.fill('60')
        self.page.once('dialog', lambda d: d.accept())
        verify.click()
        expect(area).to_contain_text('Move verified.', timeout=9000)
        expect(area).to_contain_text('Authorization 77 · moves left 1')
        expect(verify).to_have_count(0)
        expect(automatic).not_to_be_checked()
        self.assertEqual(self.requests, VERIFY[:1] + VERIFY)
        self.assertEqual(self.writes, [home.ADD, home.REMOVE])
