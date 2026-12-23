"""Activated subscriptions through the desktop handler and HTTP GET, all sockets replaced."""
from email.message import Message
from http.client import parse_headers
from io import BytesIO
import json
from threading import RLock
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from proxy_workbench.vpn.sharing import grants_panel, share as vpn_share
from tests.vpn.sharing import test_vpn_subscription as fixture


class DeviceVersions(unittest.TestCase):
    make = fixture.SubscriptionTests.make
    record = fixture.SubscriptionTests.record
    code = fixture.SubscriptionTests.code

    def setUp(self):
        fixture.SubscriptionTests.setUp(self)
        self.items = [row for row in self.items if row['proxy'].startswith('https://')]
        self.assertEqual(len(self.items), 1)
        self.enterContext(patch.object(self.subs, '_listen', return_value=9876))
        self.subs._server = Mock(server_address=('127.0.0.1', 9876))
        settings = SimpleNamespace(origin='https://owner.invalid', context=lambda: None, allows=lambda _: True)
        with patch.object(vpn_share.vpn_share_tls, 'load_settings', return_value=settings):
            self.share = vpn_share.DeviceShare(self.subs)
        self.enterContext(patch.object(self.share, '_open'))
        self.share._server = SimpleNamespace(proof_only=False)
        delivery = SimpleNamespace(state=lambda: {'revision':'test'}, matches_revision=lambda rev: rev == 'test')
        preview = SimpleNamespace(subscriptions=self.subs, share=self.share, closed=False, lock=RLock(),
                                  desk=self.desk, delivery=delivery, _now=self.subs._clock)
        self.app = SimpleNamespace(vpn_preview=preview)

    def offer(self, kind, **options):
        answer = self.subs.issue(fixture.selection(self.items), confirm=True, kind=kind, ttl=3600, **options)
        offered = self.share.offer(answer, kind=kind, minutes=10)
        return answer['grant']['id'], urlsplit(offered['invitation']).fragment

    def activate(self, kind, **options):
        key, ticket = self.offer(kind, **options)
        return key, self.share._claim(ticket)['url']

    def get(self, url, tag=None):
        request = object.__new__(vpn_share._handler(self.share))
        request.server, request.wfile = self.share._server, BytesIO()
        request.client_address = ('127.0.0.1', 6789)
        request.request_version, request.command = 'HTTP/1.1', 'GET'
        request.path = urlsplit(url).path
        request.headers = Message()
        request.headers['Host'] = urlsplit(url).netloc
        request.headers['User-Agent'] = 'Mihomo/1.19.99 sing-box/1.15.0'
        if tag:
            request.headers['If-None-Match'] = tag
        request.do_GET()
        reply = request.wfile
        reply.seek(0)
        return int(reply.readline().split()[1]), parse_headers(reply), reply.read()

    def panel(self, action='refresh-status', **values):
        return grants_panel.handler(self.app, dict(action=action, **values))

    def edit(self, key, revision, client, confirm=True):
        return self.panel('client-save', id=key, revision=revision, confirm=confirm, client=client)['row']

    def paused(self, url, tag='*'):
        code, headers, body = self.get(url, tag)
        self.assertEqual((code, body, headers['Retry-After']), (503, b'', '60'))
        for name in ('ETag', 'announce', 'profile-update-interval', 'subscription-userinfo', 'Content-Type'):
            self.assertNotIn(name, headers)

    def test_owner_floor_unknown_update_cache_revoke_and_second_device(self):
        key, url = self.activate('clash')
        _, other = self.activate('clash')
        status, headers, profile = self.get(url)
        self.assertEqual(status, 200)
        tag = headers['ETag']
        policy = dict(program='mihomo', minimum='1.20.0', version=None)
        row = self.edit(key, 0, policy)
        self.assertEqual(row['client']['profile_minimum_version'], '1.19.35')
        self.assertEqual(row['client']['status'], 'unknown')
        with patch.object(self.subs._pool, 'resolve') as resolve:
            self.paused(url, tag)
            resolve.assert_not_called()
        self.assertEqual(self.get(other)[0], 200)
        row = self.edit(key, 1, dict(policy, version='1.19.99'))
        self.assertEqual(row['client']['status'], 'old')
        self.paused(url)
        self.assertEqual(self.code(self.edit, key, 1, 'off'), 'plan_changed')
        row = self.panel('refresh-save', id=key, revision=2, confirm=True, positions=[1], limit=1, hours=4)['row']
        self.assertEqual(row['client']['status'], 'old')
        self.subs.renew(key, ttl=3600, confirm=True)
        self.paused(url)
        row = self.edit(key, 3, dict(policy, version='1.20.0'))
        self.assertEqual(row['client']['status'], 'compatible')
        self.assertEqual(self.get(url, tag)[0], 304)
        status, headers, body = self.get(url)
        self.assertEqual((status, body, headers['profile-update-interval']), (200, profile, '4'))
        self.subs.revoke(key)
        self.assertEqual(self.get(url, tag)[0], 404)

    def test_sing_box_bounds_and_edition_before_conditional_handoff(self):
        rules = dict(schema=1, rules=[dict(match='portal.invalid', action='allow')])
        key, url = self.activate('sing-box', destination_policy=rules)
        policy = dict(program='sing-box', minimum='1.11.0', version='1.10.9')
        self.assertEqual(self.edit(key, 0, policy)['client']['status'], 'old')
        self.paused(url)
        row = self.edit(key, 1, dict(policy, version='1.15.1'))
        self.assertEqual(row['client']['status'], 'unverified')
        self.paused(url)
        for revision, version in enumerate(('1.11.0', '1.15.0'), 2):
            self.edit(key, revision, dict(policy, version=version))
            status, headers, profile = self.get(url)
            self.assertEqual(status, 200)
            self.assertIn(b'portal.invalid', profile)

        def during_get(_):
            self.edit(key, 4, policy)

        with patch.object(self.subs, '_device_traffic', during_get):
            self.paused(url, headers['ETag'])
        self.paused(url)
        self.assertEqual(self.edit(key, 5, 'off')['client']['status'], 'off')
        self.assertEqual(self.get(url)[0], 200)
        for marker in ('portal.invalid', fixture.HOST, 'pwg_', *fixture.SECRETS):
            self.assertNotIn(marker, json.dumps(self.panel()))

    def test_strict_scope_version_syntax_and_confirmation(self):
        policy = dict(program='mihomo', minimum='1.19.35', version='1.19.35')
        key, ticket = self.offer('clash')
        self.assertEqual(self.code(self.edit, key, 0, policy), 'not_active')
        url = self.share._claim(ticket)['url']
        self.assertEqual(self.code(self.edit, key, 0, policy, 1), 'invalid_request')
        for change in (None, {}, dict(policy, program='sing-box'), dict(policy, extra=True)):
            self.assertEqual(self.code(self.edit, key, 0, change), 'invalid_request')
        for change in [dict(policy, minimum='1.19.34')] + [
                dict(policy, version=v) for v in ('latest', 'v1.20.0', '1.20', '1.20.00', '1.20.0-rc', 1, False)]:
            self.assertEqual(self.code(self.edit, key, 0, change), 'invalid_client_minimum')
        self.assertEqual(self.panel()['rows'][0]['revision'], 0)
        self.assertEqual(self.get(url)[0], 200)
        for kind, reason in [('base64', 'invalid_kind'), ('links', 'not_active')]:
            key, url = self.activate(kind)
            self.assertEqual(self.code(self.edit, key, 0, policy), reason)
            self.assertEqual(self.get(url)[0], 200)
