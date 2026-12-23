"""Report only the active provider pause, without sending a status probe."""
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from tests.proxies.providers import test_provider_sync_recovery as fixture
from tests.proxies.providers.test_provider_sync_recovery import KEY, NEW_KEY, page, row
from tests.support.web_support import ServerFixture


class ProviderWaitTests(unittest.TestCase):
    def setUp(self):
        self.now = 1800000000.25
        self.enterContext(patch.object(time, 'time', lambda: self.now))
        self.account = fixture.RecoveryTests()
        self.addCleanup(lambda: self.assertTrue(self.account.doCleanups()))
        self.account.setUp()
        self.call = self.account.call

    def assert_wait(self, deadline, operation, **args):
        with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$') as caught:
            self.call(operation, **args)
        self.assertEqual(vars(caught.exception), dict(code='provider_rate', retry_at=deadline))

    def test_authenticated_status_only_discloses_deadline_during_manual_pause(self):
        server = ServerFixture(self.account.home / 'loopback')
        self.addCleanup(server.close)
        server.app.personal._factory = lambda: None
        server.app.personal.sync.transport = httpx.MockTransport(self.account.respond)
        self.account.pages.extend([page(row(1)), httpx.Response(429, headers={'Retry-After': '10800'}, text=KEY)])

        def post(action, code=200, **args):
            response = server.client.post('/api/personal/provider-' + action, json=dict(storage='session', **args))
            self.assertEqual(response.status_code, code)
            self.assertEqual(response.headers['cache-control'], 'no-store')
            self.account.assert_private(response.text)
            return response.json()

        ticket = post('preview', key=KEY)['ticket']
        post('connect', confirm=True, ticket=ticket)
        baseline = post('status')
        self.assertFalse(baseline['automatic'])
        self.assertIsNone(baseline['next_sync'])
        self.assertNotIn('rate_limited_until', baseline)
        post('refresh', code=400)
        expected = dict(baseline, error='provider_rate', rate_limited_until=self.now + 10800)
        self.assertEqual(post('status'), expected)
        self.now += 10799
        self.assertEqual(post('status'), expected)
        self.assertNotIn('rate_limited_until', post('status', source='proxycheap'))
        denied = server.client.post('/api/personal/provider-status', headers={'X-Workbench-Token': ''},
                                    json=dict(storage='session'))
        self.assertEqual(denied.status_code, 403)
        self.assertNotIn('rate_limited_until', denied.text)
        self.now += 1
        self.assertEqual(post('status'), baseline)
        self.assertEqual(len(self.account.requests), 2)

    def test_preview_error_has_effective_deadline_only_for_the_submitted_key(self):
        for value, wait in (('7200', 7200), ('1', 3600), (KEY, 3600)):
            with self.subTest(value=value):
                self.account.pages.append(httpx.Response(429, headers={'Retry-After': value}, text=KEY))
                until = self.now + wait
                self.assert_wait(until, 'preview', key=KEY)
                self.now = until - 1
                self.assert_wait(until, 'preview', key=KEY)
                self.assertNotIn('rate_limited_until', self.call('status'))
                self.now = until
        self.account.pages.append(httpx.Response(403, headers={'Retry-After': '18000'}))
        with self.assertRaisesRegex(personal.PersonalError, '^provider_key$') as caught:
            self.call('preview', key=NEW_KEY)
        self.assertFalse(hasattr(caught.exception, 'retry_at'))
        self.assertFalse(self.account.vault.refs())
        self.assertEqual(len(self.account.requests), 4)

    def test_restart_and_busy_timer_do_not_extend_the_pause(self):
        self.account.connect()
        self.account.pages.extend([httpx.Response(429, headers={'Retry-After': '7200'}), page(row(1), row(2))])
        until = self.now + 7200
        self.assert_wait(until, 'refresh')
        self.account.desk.close()
        self.account.open_desk()
        self.assertEqual(self.call('status')['rate_limited_until'], until)
        self.assert_wait(until, 'refresh')
        enabled = self.call('configure', confirm=True, automatic=True)
        self.assertEqual((enabled['next_sync'], enabled['rate_limited_until']), (until, until))
        self.now = until
        desk = self.account.desk
        with patch.object(desk, 'worker', threading.current_thread()):
            with self.assertRaisesRegex(personal.PersonalError, '^busy$'):
                desk.sync._fetch('system', None, scheduled=True)
        status = self.call('status')
        self.assertEqual(status['next_sync'], until + 60)
        self.assertNotIn('rate_limited_until', status)
        self.assertEqual(self.call('refresh')['unchanged'], 2)
        self.assertEqual(len(self.account.requests), 2)

    def test_retry_after_on_an_unrelated_error_is_not_a_rate_limit(self):
        self.account.connect()
        self.call('configure', automatic=True, confirm=True)
        self.account.pages.append(httpx.Response(500, headers={'Retry-After': '10800'}))
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$') as caught:
            self.call('refresh')
        self.assertFalse(hasattr(caught.exception, 'retry_at'))
        status = self.call('status')
        self.assertEqual((status['error'], status['next_sync']), ('provider_unavailable', self.now + 3600))
        self.assertNotIn('rate_limited_until', status)
