"""Inject valid JSON with weaker routing at the renderer boundary, never the verifier."""
from contextlib import contextmanager, redirect_stderr, redirect_stdout
import io
import json
import os
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.clients import policy_review as device_policy_review
from proxy_workbench.vpn import core as vpn_core, personal as vpn_personal
from proxy_workbench.vpn.sharing import server as vpn_subscription
from tests.vpn.sharing import test_vpn_subscription as fixture


KINDS = ('clash', 'sing-box')
FAULTS = ('allow_blocked', 'direct', 'drop_block', 'mutate_input')
ALLOWED, BLOCKED = 'private-allowed.invalid', 'private-blocked.invalid'


def policy():
    return dict(schema=1, rules=[dict(match=ALLOWED, action='allow'), dict(match=BLOCKED, action='block')])


@contextmanager
def faulty_renderer(kind, fault):
    original = vpn_subscription._RENDER[kind]
    rendered = []

    def weaken(exits, **kwargs):
        if fault == 'mutate_input':
            # A renderer might normalize its argument in place. The approved
            # policy used for verification must be a separate object.
            kwargs['destination_policy']['rules'][1]['action'] = 'allow'
        doc = json.loads(original(exits, **kwargs).to_bytes())
        rules = doc.get('route', doc)['rules']
        if fault == 'drop_block':
            del rules[2]
        elif fault == 'allow_blocked':
            rules[2] = (f'DOMAIN,{BLOCKED},Personal' if kind == 'clash' else
                        dict(domain=[BLOCKED], action='route', outbound='Personal'))
        elif fault == 'direct':
            if kind == 'clash':
                rules[-1] = 'MATCH,DIRECT'
            else:
                doc['outbounds'].append(dict(type='direct', tag='direct'))
                rules[-1] = dict(action='route', outbound='direct')
        rendered.append(True)
        return vpn_core.PrivateConfig(json.dumps(doc).encode())

    with patch.dict(vpn_subscription._RENDER, {kind: weaken}):
        yield rendered


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private grant storage')
class ProfileTamper(unittest.TestCase):
    # A disposable desk with synthetic session entries, no OS vault and a
    # loopback-only server. The fixture also installs the offline guard.
    setUp = fixture.SubscriptionTests.setUp
    make = fixture.SubscriptionTests.make
    record = fixture.SubscriptionTests.record
    request = fixture.SubscriptionTests.request
    code = fixture.SubscriptionTests.code
    assert_private_headers = fixture.SubscriptionTests.assert_private_headers

    def issue(self, kind):
        return fixture.SubscriptionTests.issue(self, kind=kind, ttl=120, include_credentials=True,
                                               confirm_credentials=True, destination_policy=policy())

    def assert_private(self, output='', token=None):
        store = self.subs._store
        text = output + json.dumps([self.subs.status(), store.status(), store.activity(deliveries=True),
                                    store.journal()])
        for marker in (*fixture.SECRETS, fixture.HOST, ALLOWED, BLOCKED, 'pwg_', '/sub/', token):
            if marker:
                self.assertFalse(marker in text, 'private material in public diagnostics')

    def assert_denied(self, url):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status, headers, body = self.request(url)
        self.assertEqual(status, 404)
        self.assertEqual(len(body), 0)
        self.assert_private_headers(headers)
        self.assertNotIn('profile-title', headers)
        self.assertNotIn('subscription-userinfo', headers)
        self.assert_private(out.getvalue() + err.getvalue() + json.dumps(headers), url.rsplit('/', 1)[1])

    def test_issue_checks_before_creating_grant_or_listener(self):
        for fault in FAULTS:
            for kind in KINDS:
                with self.subTest(kind=kind, fault=fault), faulty_renderer(kind, fault) as rendered:
                    with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
                        code = self.code(self.issue, kind)
                    self.assertEqual(code, 'invalid_policy')
                    self.assertEqual(len(rendered), 1)
                    self.assertFalse(self.subs.status()['listening'])
                    self.assertFalse(self.subs._store.status()['grants'])
                    self.assertEqual(self.code(self.subs._pool.resolve), 'approval_required')
                    self.assert_private(out.getvalue() + err.getvalue())

    def test_restricted_token_cannot_be_resolved_into_unscoped_exits(self):
        for kind in KINDS:
            answer = self.issue(kind)
            token = answer['url'].rsplit('/', 1)[1]
            with patch.object(vpn_personal.PersonalPool, 'resolve') as resolve:
                self.assertEqual(self.code(self.subs._pool.resolve_grant, self.subs._store, token), 'denied')
                resolve.assert_not_called()
            self.assert_private(token=token)
            self.subs.revoke(answer['grant']['id'])
            self.assert_denied(answer['url'])

    def test_changed_renderer_on_real_refresh_revokes_and_never_replays_previous_profile(self):
        for kind in KINDS:
            for fault in FAULTS:
                with self.subTest(kind=kind, fault=fault):
                    answer = self.issue(kind)
                    key, url = answer['grant']['id'], answer['url']
                    status, headers, body = self.request(url)
                    self.assertEqual(status, 200)
                    self.assert_private_headers(headers)
                    self.assertTrue(device_policy_review.verify(body, kind, policy()))
                    self.assertTrue(all(marker.encode() in body for marker in fixture.SECRETS))
                    with faulty_renderer(kind, fault) as rendered:
                        self.assert_denied(url)
                        self.assertEqual(len(rendered), 1)
                    self.assert_denied(url)
                    self.assertEqual(self.code(self.subs.renew, key, ttl=300, confirm=True), 'unknown_grant')
                    activity = self.subs._store.activity(deliveries=True)['grants']
                    grant = next(row for row in activity if row['id'] == key)
                    self.assertEqual((grant['state'], grant['sent']), ('revoked', 1))

    def test_renewal_refuses_weak_profile_without_extending_lifetime(self):
        for kind in KINDS:
            for fault in FAULTS:
                with self.subTest(kind=kind, fault=fault):
                    answer = self.issue(kind)
                    key = answer['grant']['id']
                    self.subs.renew(key, ttl=180, confirm=True)
                    before = self.subs.status()
                    with faulty_renderer(kind, fault) as rendered:
                        code = self.code(self.subs.renew, key, ttl=300, confirm=True)
                        self.assertEqual(code, 'invalid_policy')
                        self.assertEqual(len(rendered), 1)
                        self.assertEqual(self.subs.status(), before)
                        self.assertEqual(self.code(self.subs._pool.resolve), 'approval_required')
                        self.assert_denied(answer['url'])
                    self.assert_denied(answer['url'])
