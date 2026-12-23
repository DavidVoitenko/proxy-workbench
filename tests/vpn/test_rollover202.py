"""Owner checks of one activated profile, including real TLS and pinned local cores."""
import json
import os
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_check as checker
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.vpn.exits import VpnError
from tests.vpn import test_subscription_client151 as fixture


_SING = 'PROXY_WORKBENCH_TEST_SING_BOX'
_MIHOMO = 'PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE'


class Rollover(unittest.TestCase):
    start = fixture.SubscriptionClient.start
    grant = fixture.SubscriptionClient.grant
    post = fixture.SubscriptionClient.post
    claim = fixture.SubscriptionClient.claim
    record = fixture.SubscriptionClient.record
    setUp = fixture.SubscriptionClient.setUp
    activate = fixture.SubscriptionClient.activate
    compose = fixture.SubscriptionClient.compose
    panel = fixture.SubscriptionClient.panel
    unchanged = fixture.SubscriptionClient.unchanged

    def change(self, key, client, status=200):
        response = self.owner.post('/api/grants-panel', json=dict(
            action='client-save', id=key, revision=self.panel(key)['revision'], confirm=True, client=client))
        self.assertEqual(response.status_code, status, response.json().get('code'))

    def paused(self, url, tag, **extra):
        reply = self.remote.get(url, headers={'If-None-Match': tag, **extra})
        self.assertEqual((reply.status_code, reply.content, reply.headers.get('retry-after')), (503, b'', '60'))
        for name in ('etag', 'announce', 'profile-update-interval', 'subscription-userinfo', 'content-type'):
            self.assertNotIn(name, reply.headers)

    def test_preview_rejects_stale_consent_without_launch_or_use(self):
        key, url = self.activate(format='sing-box')
        other, _ = self.activate(format='sing-box')
        rollover = self.preview.subscriptions.rollover_client
        pin = checker.Pin(str(Path(__file__).resolve()), '0' * 64)
        options = dict(pin=pin, minimum='1.12.0', version='1.14.9')
        with patch.object(checker, '_invoke', side_effect=AssertionError('unexpected launch')):
            pending = self.post('invite', **self.options, confirm_share=True)
            local = self.post('issue', **self.options)
            for record in (pending, local):
                with self.assertRaisesRegex(VpnError, 'not_active'):
                    rollover(record['grant']['id'], **options)
            with self.assertRaisesRegex(VpnError, 'invalid_kind'):
                rollover(self.activate(format='base64')[0], **options)
            plan = rollover(key, **options)
            for target, change in [(other, {}), (key, {'minimum': '1.13.0'}), (key, {'version': '1.14.8'}),
                                   (key, {'pin': checker.Pin(pin.path, '1' * 64)})]:
                with self.assertRaisesRegex(VpnError, 'plan_changed'):
                    rollover(target, **dict(options, **change), confirm=plan['confirmation'])
            self.compose(key, plan['revision'], [1], 1)
            with self.assertRaisesRegex(VpnError, 'plan_changed'):
                rollover(key, **options, confirm=plan['confirmation'])
        grant = next(row['grant'] for row in self.preview.subscriptions.status()['served']
                     if row['grant']['id'] == key)
        self.assertEqual(grant['uses'], 0)
        self.assertEqual(self.panel(key)['client']['status'], 'off')
        self.assertEqual(self.remote.get(url).status_code, 200)

    @unittest.skipUnless(os.environ.get(_SING), 'requires a local pinned sing-box')
    def test_sing_box_upgrade_keeps_access_scope_and_pauses_on_replacement(self):
        key, url = self.activate(format='sing-box', include_credentials=True, confirm_credentials=True,
                                 destination_policy={'schema': 1, 'rules': [{'match': 'shop.invalid', 'action': 'allow'}]})
        owner = self.preview.subscriptions
        old = self.remote.get(url).headers['etag']
        self.compose(key, self.panel(key)['revision'], [1], 1)
        initial = self.remote.get(url)
        tag = initial.headers['etag']
        self.assertNotEqual(old, tag)
        self.assertIn('shop.invalid', initial.text)
        self.assertEqual(initial.text.count('fixture-password-'), 1)
        self.change(key, dict(program='sing-box', minimum='1.12.0', version='1.11.0'))
        self.paused(url, tag)
        local = self.home.resolve() / 'test-core'
        shutil.copy(os.environ[_SING], local)
        pin = checker.Pin(str(local), os.environ[_SING + '_SHA256'])
        version = os.environ[_SING + '_VERSION']
        options = dict(pin=pin, version=version, minimum='1.13.0')
        plan = owner.rollover_client(key, **options)
        self.assertEqual((plan['previous_minimum'], plan['credentials']), ('1.12.0', True))
        self.assertEqual(len(plan['members']), 1)
        with patch.object(checker, 'check', wraps=checker.check) as checked:
            result = owner.rollover_client(key, **options, confirm=plan['confirmation'])
            self.assertEqual(checked.call_args.args[3], initial.content)
        for marker in ('fixture-password-', 'shop.invalid', 'pwg_', str(local)):
            self.assertNotIn(marker, json.dumps([plan, result, self.panel(key)]))
        self.assertEqual(self.panel(key)['client']['version'], version)
        self.assertEqual(self.remote.get(url).content, initial.content)
        self.unchanged(url, tag, '4')
        with self.assertRaisesRegex(VpnError, 'invalid_client_minimum'):
            owner.rollover_client(key, **dict(options, minimum='1.12.0'))
        with self.assertRaisesRegex(VpnError, 'incompatible_target'):
            owner.rollover_client(key, **dict(options, version='1.12.0'))
        self.change(key, 'off', 409)
        self.change(key, dict(program='sing-box', minimum='1.12.0', version=version), 409)
        self.change(key, dict(program='sing-box', minimum='1.13.0', version='1.12.0'))
        self.paused(url, tag)
        self.change(key, dict(program='sing-box', minimum='1.13.0', version=version))
        self.unchanged(url, tag, '4')
        owner.renew(key, ttl=3600, confirm=True)
        self.unchanged(url, tag, '4')

        def replace_before_handoff(_):
            local.rename(local.with_suffix('.saved'))
            local.write_bytes(b'changed')

        with patch.object(checker, '_invoke', side_effect=AssertionError('GET ran a binary')):
            with patch.object(owner, '_device_traffic', side_effect=replace_before_handoff):
                self.paused(url, tag)
            self.paused(url, '*')
        self.assertEqual(self.panel(key)['attempt']['reason'], 'core_profile')
        local.with_suffix('.saved').replace(local)
        plan = owner.rollover_client(key, **options)
        owner.rollover_client(key, **options, confirm=plan['confirmation'])
        self.unchanged(url, tag, '4')

    @unittest.skipUnless(os.environ.get(_MIHOMO), 'requires a local pinned Mihomo archive')
    def test_mihomo_rechecks_after_edit_and_rerenders_on_confirmation(self):
        key, url = self.activate()
        owner = self.preview.subscriptions
        initial = self.remote.get(url)
        tag = initial.headers['etag']
        folder = self.home / 'validation'
        vpn_distribution.install(folder, archive=Path(os.environ[_MIHOMO]))
        binary, sha, release = vpn_distribution.resolve_pinned(folder)
        options = dict(pin=checker.Pin(str(binary), sha), version=release[1:], minimum='1.19.35')
        wrong = dict(options, version='1.19.99')
        plan = owner.rollover_client(key, **wrong)
        with self.assertRaisesRegex(VpnError, 'plan_changed'):
            owner.rollover_client(key, **wrong, confirm=plan['confirmation'])
        self.assertEqual(self.panel(key)['client']['status'], 'off')
        plan = owner.rollover_client(key, **options)
        owner.rollover_client(key, **options, confirm=plan['confirmation'])
        self.unchanged(url, tag, '1')
        self.paused(url, '*', **{'X-PWB-Mihomo-Profile': '1'})
        plan = owner.rollover_client(key, **options)
        check = checker.check

        def edit_during_check(*args, **kwargs):
            result = check(*args, **kwargs)
            self.compose(key, self.panel(key)['revision'], [1], 1)
            return result

        with patch.object(checker, 'check', side_effect=edit_during_check), self.assertRaisesRegex(VpnError, 'plan_changed'):
            owner.rollover_client(key, **options, confirm=plan['confirmation'])
        self.paused(url, tag)
        plan = owner.rollover_client(key, **options)
        owner.rollover_client(key, **options, confirm=plan['confirmation'])
        updated = self.remote.get(url, headers={'If-None-Match': tag})
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(len(updated.json()['proxies']), 1)
        self.unchanged(url, updated.headers['etag'], '4')
