"""Decodo desktop recovery with synthetic credentials, HTTP and clock."""
from dataclasses import replace
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

from proxy_workbench.proxies.own import desk as personal
from proxy_workbench.proxies.providers import decodo as provider_decodo, sync as provider_sync
from tests.proxies.own import test_decodo196 as fixture


TAG = '"usage-2"'
USERS = '/v2/sub-users'
CATALOG = '/v2/endpoints/random'


def users(used, **headers):
    return httpx.Response(200, json=[dict(fixture.USER, traffic=used)], headers=headers)


def catalog():
    return httpx.Response(200, json=[fixture.GATE], headers={'Set-Cookie': 'opaque=1'})


class DecodoRecovery(unittest.TestCase):
    start = fixture.Decodo.start
    call = fixture.Decodo.call
    connect = fixture.Decodo.connect

    def setUp(self):
        self.now = 1800000000
        self.enterContext(patch('time.time', side_effect=lambda: self.now))
        fixture.Decodo.setUp(self)
        self.connect(automatic=True, interval_minutes=15)
        self.original = self.desk.handle('list', {})['items']
        self.references = self.vault.refs()
        self.requests = []
        self.replies = []
        self.desk.sync.transport = httpx.MockTransport(self.respond)

    def respond(self, request):
        self.requests.append((request.url.path, request.headers.get('if-none-match')))
        self.assertIn(request.url.path, (USERS, CATALOG))
        self.assertEqual(str(request.url), 'https://api.decodo.com' + request.url.path)
        self.assertEqual(request.method, 'GET')
        self.assertEqual(request.headers.get('authorization'), fixture.KEY if request.url.path == USERS else None)
        self.assertNotIn('cookie', request.headers)
        for marker in (fixture.LOGIN, fixture.PASSWORD):
            self.assertNotIn(marker, str(dict(request.headers)))
        response = self.replies.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    def check_saved(self, used=1.13):
        status = self.call('status')
        self.assertEqual(status['usage_gb'], dict(used=used, limit=10))
        self.assertEqual(self.desk.handle('list', {})['items'], self.original)
        self.assertEqual(self.vault.refs(), self.references)
        self.assertFalse(self.replies)
        self.assertNotIn(TAG, str(status))
        return status

    def interrupt(self, **headers):
        self.replies.extend([users(2, **headers), httpx.ReadError(fixture.KEY)])
        with self.assertRaisesRegex(personal.PersonalError, '^provider_unavailable$'):
            self.call('refresh')
        self.assertEqual(self.requests, [(USERS, None), (CATALOG, None)])
        self.requests.clear()

    def tick(self):
        # Run the timer Workbench actually armed, without a wall-clock delay.
        timer = self.desk.sync.timer
        timer.cancel()
        clock = SimpleNamespace(current_thread=lambda: timer, Timer=threading.Timer)
        with patch.object(provider_sync, 'threading', clock):
            timer.function(*timer.args)

    def test_scheduled_recovery_waits_out_outage_then_validates_once(self):
        self.now += 900
        self.replies.extend([users(2, ETag=TAG), httpx.ReadError(fixture.KEY)])
        with patch.object(provider_decodo, '_selected', wraps=provider_decodo._selected) as parsed:
            self.tick()
            self.assertEqual(self.check_saved()['error'], 'provider_unavailable')
            self.now += 900
            self.replies.append(httpx.Response(503, headers={'Retry-After': '1200'}))
            self.tick()
            self.assertEqual(self.check_saved()['next_sync'], self.now + 1200)
            self.now += 1199
            with self.assertRaisesRegex(personal.PersonalError, '^provider_rate$'):
                self.call('refresh')
            self.assertEqual(self.requests, [(USERS, None), (CATALOG, None), (CATALOG, None)])
            self.now += 1
            self.replies.extend([catalog(), httpx.Response(304, headers={'ETag': TAG})])
            self.tick()
            self.assertEqual(parsed.call_count, 1)
        self.assertEqual(self.requests[3:], [(CATALOG, None), (USERS, TAG)])
        status = self.check_saved(2)
        self.assertEqual((status['last_sync'], status['next_sync'], status['error']), (self.now, self.now + 900, ''))
        self.assertNotIn(TAG.encode(), (self.home / personal.PRIVATE_DB).read_bytes())
        self.replies.extend([users(3), catalog()])
        self.call('refresh')
        self.assertEqual(self.requests[-2:], [(USERS, None), (CATALOG, None)])
        self.check_saved(3)

    def test_inconclusive_validator_needs_a_full_read(self):
        for headers in ({}, {'ETag': 'W/' + TAG}, {'ETag': '"other"'},
                        {'ETag': TAG, 'Cache-Control': 'no-store'}, {'ETag': TAG, 'Link': 'untrusted'}):
            with self.subTest(headers=headers):
                self.interrupt(ETag=TAG)
                self.replies.extend([catalog(), httpx.Response(304, headers=headers), users(4)])
                self.call('refresh')
                self.assertEqual(self.requests, [(CATALOG, None), (USERS, TAG), (USERS, None)])
                self.check_saved(4)
                self.requests.clear()

    def test_recreated_exhausted_or_revoked_login_never_commits_cached_reading(self):
        for reply, code in ((httpx.Response(200, json=[dict(fixture.USER, id=22)]), 'provider_conflict'),
                            (users(10), 'decodo_exhausted'), (httpx.Response(401), 'provider_key'),
                            (httpx.Response(200, json=[]), 'decodo_unavailable')):
            with self.subTest(code=code):
                self.interrupt(ETag=TAG)
                self.replies.extend([catalog(), reply])
                with self.assertRaisesRegex(personal.PersonalError, '^' + code + '$'):
                    self.call('refresh')
                self.assertEqual(self.requests, [(CATALOG, None), (USERS, TAG)])
                self.check_saved()
                self.requests.clear()

    def test_gateway_first_without_storing_private_or_weak_tags(self):
        for headers in ({}, {'ETag': 'W/' + TAG}, {'ETag': TAG, 'Cache-Control': 'no-store'},
                        {'ETag': '"' + fixture.KEY + '"'}, {'ETag': '"' + fixture.LOGIN + '"'}):
            with self.subTest(headers=headers):
                self.interrupt(**headers)
                self.replies.extend([catalog(), users(5)])
                self.call('refresh')
                self.assertEqual(self.requests, [(CATALOG, None), (USERS, None)])
                self.check_saved(5)
                self.requests.clear()

    def test_new_credential_revision_must_start_clean(self):
        self.interrupt(ETag=TAG)
        ref = next(r for r in self.references if self.vault.get(r).username == 'decodo')
        payload = self.vault.get(ref)
        self.vault.stage(ref, replace(payload, revision=payload.revision + 1))
        self.vault.mark_ready(ref)
        self.replies.extend([users(3), catalog()])
        self.call('refresh')
        self.assertEqual(self.requests, [(USERS, None), (CATALOG, None)])
        self.check_saved(3)
