"""Opt-in Chrome acceptance for Webshare. Only the local GUI uses a socket."""
import os
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import sync as provider_sync
from proxy_workbench.base import secrets
from tests.proxies.checks import test_personal_browser as browser
from tests.proxies.providers.test_provider_sync_recovery import HOST, KEY, PASSWORD, page, row


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class WebshareAcceptance(unittest.TestCase):
    # Reuse the disposable, loopback-only browser and its offline guard.
    setUp = browser.PersonalBrowser.setUp
    button = staticmethod(browser.PersonalBrowser.button)

    def test_confirm_then_scheduled_replacement_failures_and_removal_review(self):
        from playwright.sync_api import expect

        desk = self.server.app.personal
        vault = secrets.MemoryVault()
        desk._factory = lambda: vault
        blocked = personal.engine._is_blocked_source_ip
        self.enterContext(patch.object(personal.engine, '_is_blocked_source_ip',
                                       lambda ip: str(ip) != HOST and blocked(ip)))
        now = time.time()
        clock = SimpleNamespace(time=lambda: now, monotonic=time.monotonic)
        self.enterContext(patch.object(provider_sync, 'time', clock))
        rearmed = threading.Event()

        def timer(delay, callback, args):
            # Keep the actual timer and callback. Shorten only the hourly
            # wait, never the preview TTL or the provider's recorded due date.
            if delay == 3600:
                delay = 2
                rearmed.set()
            return threading.Timer(delay, callback, args=args)

        scheduler = SimpleNamespace(Timer=timer, current_thread=threading.current_thread)
        self.enterContext(patch.object(provider_sync, 'threading', scheduler))

        first, second = row(1, port=8001), row(2, port=8002)
        rotated = row(1, port=8011, password='updated-password-canary')
        replacement = row(3, port=8003)
        replies = [page(first, second)]
        requests = []

        def respond(request):
            requests.append((request.method, request.url.host, request.url.path, request.url.params['page'],
                             request.headers.get('authorization') == 'Token ' + KEY))
            return replies.pop(0)

        desk.sync.transport = httpx.MockTransport(respond)
        panel = self.page.locator('#personal-providers')
        personal_panel = self.page.locator('#personal-proxies')
        open_providers = panel.get_by_role('button', name='Providers · Webshare')
        hourly = panel.get_by_label('Refresh every hour while Workbench runs', exact=True)

        def rows(*ports):
            self.button(personal_panel, 'My proxies').click()
            table = personal_panel.locator('tbody tr')
            expect(table).to_have_count(len(ports))
            for port in ports:
                expect(table.filter(has_text=f'http://{HOST}:{port}')).to_have_count(1)
            for marker in (KEY, PASSWORD, rotated['password'], 'fixture-user-'):
                self.assertNotIn(marker, personal_panel.inner_html() + panel.inner_html())

        def status():
            return desk.handle('provider-status', {'storage': 'system', 'source': 'webshare'})

        def snapshot():
            return desk.handle('list', {})['items'], set(vault.refs()), status()['last_sync']

        def next_hour(*pages):
            nonlocal now
            self.assertEqual(status()['next_sync'], now + 3600)
            # An already armed timer must pick up the changed snapshot on its
            # own, publish the result and schedule the next hourly attempt.
            with desk.lock:
                before = len(requests)
                replies.extend(pages)
                rearmed.clear()
                now += 3600
            self.assertTrue(rearmed.wait(10))
            self.assertTrue(status()['automatic'])
            self.assertEqual(status()['next_sync'], now + 3600)
            self.assertFalse(replies)
            self.assertEqual(requests[before:], [
                ('GET', 'proxy.webshare.io', '/api/v2/proxy/list/', str(i), True)
                for i in range(1, len(pages) + 1)])

        started = time.perf_counter()
        open_providers.click()
        panel.locator('select:has(option[value=system])').select_option('system')
        key = panel.get_by_label('Webshare API key', exact=True)
        key.fill(KEY)
        self.button(panel, 'Preview list').click()
        expect(panel).to_contain_text('New 2')
        expect(key).to_have_value('')
        self.assertFalse(vault.refs())
        self.assertFalse(desk.handle('list', {})['items'])
        hourly.check()
        self.page.once('dialog', lambda dialog: dialog.accept())
        self.button(panel, 'Connect and import').click()
        expect(panel).to_contain_text('Managed entries 2')
        expect(hourly).to_be_checked()
        rows(8001, 8002)
        elapsed = time.perf_counter() - started
        print(f'Webshare synthetic GUI connection: {elapsed:.3f}s')
        self.assertLess(elapsed, 60)
        self.assertEqual(requests, [('GET', 'proxy.webshare.io', '/api/v2/proxy/list/', '1', True)])
        self.assertEqual(len(vault.refs()), 3)
        self.assertTrue(rearmed.is_set())
        self.assertTrue(any(vault.get(ref).password == KEY for ref in vault.refs()))

        next_hour(page(rotated, replacement))
        self.assertEqual(status()['error'], '')
        self.assertEqual(status()['last_sync'], now)
        rows(8011, 8003)
        saved = snapshot()
        self.assertTrue(any(vault.get(ref).password == rotated['password'] for ref in vault.refs()))

        for pages, error, message in (
            ([httpx.Response(401, text=KEY)], 'provider_key', 'Check your API key and plan permissions.'),
            ([httpx.Response(429, text=KEY)], 'provider_rate', 'Request limit reached · Earliest retry'),
            ([page(first, count=2, more='https://ignored.invalid/'), page(count=2)],
             'provider_format', 'The provider sent an incomplete or unexpected list.'),
            ([page(rotated)], 'provider_reduced', 'Review the changes before removing saved proxies.'),
        ):
            with self.subTest(error=error):
                next_hour(*pages)
                self.assertEqual(status()['error'], error)
                self.assertEqual(snapshot(), saved)
                # Reopening fetches account status only. It must not sync.
                self.button(panel, 'Close').click()
                open_providers.click()
                expect(panel).to_contain_text(message)
                if error == 'provider_rate':
                    stamp = self.page.evaluate("at => new Date(at * 1000).toLocaleString('en')", now + 3600)
                    expect(panel.get_by_role('status')).to_have_text(f'{message} {stamp}')
                rows(8011, 8003)

        replies.append(page(rotated))
        self.button(panel, 'Review changes').click()
        apply = self.button(panel, 'Apply changes')
        expect(apply).to_be_visible()
        expect(panel).to_contain_text('removed 1')
        self.page.once('dialog', lambda dialog: dialog.dismiss())
        apply.click()
        self.assertEqual(snapshot(), saved)
        self.page.once('dialog', lambda dialog: dialog.accept())
        apply.click()
        expect(panel).to_contain_text('Managed entries 1')
        rows(8011)
        self.assertEqual(status()['error'], '')
        self.assertEqual(len(vault.refs()), 2)
        self.assertFalse(replies)
        self.assertEqual(len(requests), 8)
