"""One real Mihomo process, scheduled HTTPS reads and desktop changes on loopback."""
import json
import os
from pathlib import Path
import queue
import ssl
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import controller as vpn_controller, core as vpn_core, distribution as vpn_distribution
from proxy_workbench.vpn.sharing import grants as vpn_grants
from tests.proxies.own import test_country_export_flow134 as countries
from tests.vpn import test_subscription_client151 as fixture


STARTUP = {'X-PWB-Mihomo-Profile': '1'}
POLICY = {'schema': 1, 'rules': [{'match': 'shop.invalid', 'action': 'allow'}]}


class ScheduledSubscription(unittest.TestCase):
    start = fixture.SubscriptionClient.start
    grant = fixture.SubscriptionClient.grant
    post = fixture.SubscriptionClient.post
    claim = fixture.SubscriptionClient.claim
    record = fixture.SubscriptionClient.record
    setUp = fixture.SubscriptionClient.setUp
    activate = fixture.SubscriptionClient.activate
    compose = fixture.SubscriptionClient.compose
    panel = fixture.SubscriptionClient.panel

    def test_explicit_config_keeps_rules_and_has_independent_validators(self):
        key, url = self.activate(destination_policy=POLICY, include_credentials=True, confirm_credentials=True)
        other = self.activate()[1]
        normal = self.remote.get(url)
        original = normal.headers['etag']
        self.assertIn('fixture-password-', normal.text)
        self.assertNotIn('pwg_', normal.text)
        startup = self.remote.get(url, headers={**STARTUP, 'If-None-Match': original})
        self.assertEqual(startup.status_code, 200)
        self.assertIn('no-store', startup.headers['cache-control'])
        self.assertIn('X-PWB-Mihomo-Profile', startup.headers['vary'])
        self.assertNotIn('fixture-password-', startup.text)
        self.assertNotIn('fixture-login-', startup.text)
        profile = startup.json()
        self.assertEqual(profile['rules'], normal.json()['rules'])
        self.assertNotIn('proxies', profile)
        self.assertEqual(profile['proxy-groups'], [{'name': 'Personal', 'type': 'select',
                                                   'use': ['Approved'], 'empty-fallback': 'REJECT'}])
        provider = profile['proxy-providers']['Approved']
        self.assertTrue(provider['url'] == url)
        self.assertEqual(provider['proxy'], 'DIRECT')
        self.assertNotEqual(provider['path'], self.remote.get(other, headers=STARTUP).json()[
            'proxy-providers']['Approved']['path'])
        conditional = {**STARTUP, 'If-None-Match': startup.headers['etag']}
        self.assertNotEqual(original, conditional['If-None-Match'])
        self.assertEqual(self.remote.get(url, headers=conditional).status_code, 304)
        self.assertEqual(self.remote.get(url, headers={'If-None-Match': startup.headers['etag']}).status_code, 200)
        self.compose(key, self.panel(key)['revision'], [1, 2], 2)
        update = self.remote.get(url, headers=conditional)
        self.assertEqual(update.status_code, 200)
        self.assertTrue(self.panel(key)['pending'])
        self.assertEqual(update.json()['proxy-providers']['Approved']['interval'], 14400)
        self.assertEqual(self.remote.get(url, headers={'If-None-Match': original}).status_code, 304)
        self.assertFalse(self.panel(key)['pending'])
        self.post('revoke', id=key, confirm=True)
        self.denied(url, {**STARTUP, 'If-None-Match': update.headers['etag']})

    def denied(self, url, headers):
        answer = self.remote.get(url, headers=headers)
        self.assertEqual(answer.status_code, 404)
        self.assertFalse(answer.content)
        for field in ('etag', 'announce', 'profile-update-interval', 'subscription-userinfo'):
            self.assertNotIn(field, answer.headers)

    def test_require_exact_opt_in_and_supported_https_profile(self):
        for choices in ({'format': 'sing-box'}, {'format': 'base64'}, {'country_routes': countries.ROUTES}):
            _, url = self.activate(**choices)
            self.denied(url, STARTUP)
            self.assertEqual(self.remote.get(url).status_code, 200)
        _, url = self.activate()
        self.denied(url, list(STARTUP.items()) * 2)
        self.denied(url, {'X-PWB-Mihomo-Profile': '0'})
        self.assertEqual(self.remote.get(url).status_code, 200)
        local = self.post('issue', **self.options)
        self.denied(local['url'], STARTUP)

    def test_same_tag_cannot_authorize_changed_site_rules_or_rotated_access(self):
        key, url = self.activate(destination_policy=POLICY)
        first = self.remote.get(url, headers=STARTUP)
        # Simulate another writer replacing both the policy and its valid checksum.
        # Site rules are fixed at issue. A live subscription must refuse this change.
        text = vpn_grants._policy_text(dict(schema=1, rules=[]))
        with self.preview.subscriptions._store._transaction() as db:
            db.execute('UPDATE grants SET destination_policy=?, destination_digest=? WHERE id=?',
                       (text, vpn_grants._policy_digest(key, text), key))
        self.denied(url, {**STARTUP, 'If-None-Match': first.headers['etag']})

        _, url = self.activate()
        old = self.remote.get(url).headers['etag']
        entry = self.entries[0]
        result = self.owner.post('/api/personal/rotate', json=dict(ids=[entry['id']], password='new-fixture'))
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()['changed'], [entry['id']])
        entry['revision'] += 1
        self.record(0, 'DE')
        self.denied(url, {'If-None-Match': old})

    @unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE') and sys.platform == 'darwin',
                         'requires the locally pinned macOS Mihomo archive')
    def test_scheduled_refresh_and_revocation(self):
        with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[2] / 'packaging'), *sys.path]):
            import vpn_core_lab as lab

        _, other = self.activate()
        key, url = self.activate(destination_policy=POLICY)
        first = self.remote.get(url)
        initial = first.json()['proxies']
        profile = self.remote.get(url, headers=STARTUP).json()
        provider = profile['proxy-providers']['Approved']
        self.assertEqual(provider['interval'], 3600)
        provider['interval'] = 1  # Accelerate only the client timer.
        # This spelling is part of the pinned core's TLS configuration.
        root, = self.tls.client.get_ca_certs(binary_form=True)
        profile['tls'] = {'custom-certifactes': [ssl.DER_cert_to_PEM_cert(root)]}

        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        data = folder / 'data'
        vpn_distribution.install(data, archive=Path(os.environ['PROXY_WORKBENCH_TEST_MIHOMO_ARCHIVE']))
        binary, _, version = vpn_distribution.resolve_pinned(data)
        env = {key: str(folder) for key in ('HOME', 'TMPDIR', 'XDG_CONFIG_HOME')}
        with vpn_core.reserve_ports() as ports:
            profile.update({'external-controller': f'127.0.0.1:{ports.control_port}', 'secret': ports.secret})
        sandbox = lab.PROFILE + f'(allow network-outbound (remote tcp "localhost:{self.tls.port}"))\n'
        command = ['/usr/bin/sandbox-exec', '-D', 'LAB=' + str(folder), '-p', sandbox,
                   binary, '-d', folder, '-f', '-']

        def declaration(version):
            client = dict(program='mihomo', minimum='1.19.35', version=version)
            response = self.owner.post('/api/grants-panel', json=dict(
                action='client-save', id=key, revision=self.panel(key)['revision'], confirm=True, client=client))
            self.assertEqual(response.status_code, 200)

        declaration(None)
        events = queue.Queue()
        handler = self.preview.share._server.RequestHandlerClass
        reply = handler._reply

        def watch(request, status, *args, **kwargs):
            result = reply(request, status, *args, **kwargs)
            events.put((status, request.headers.get('If-None-Match'), kwargs.get('tag')))
            return result

        self.enterContext(patch.object(handler, '_reply', watch))
        log = self.enterContext(tempfile.TemporaryFile(dir=folder))
        child = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=log, stderr=log,
                                 env=env, cwd=folder, umask=0o077)
        self.addCleanup(lab._stop, child)
        with child.stdin:
            child.stdin.write(json.dumps(profile).encode())

        def expect(status, *, previous=None):
            try:
                code, sent, tag = events.get(timeout=6)
                if previous is not None:
                    # Startup may retry immediately, before the next timer tick.
                    for _ in range(3):
                        if code != previous:
                            break
                        code, sent, tag = events.get(timeout=6)
            except queue.Empty:
                self.fail(f'No scheduled response {status}, core exit code {child.poll()}')
            self.assertEqual(code, status)
            return sent, tag

        self.assertEqual(expect(503), (None, None))
        # The second attempt starts after the core installs the empty group.
        self.assertEqual(expect(503), (None, None))
        controller = vpn_controller.Controller(ports, folder, lambda peer: lab.owns(child, peer), expected_version=version)
        controller.verify()
        group = json.loads(controller._call('GET', '/proxies/Personal', expect=200))
        self.assertEqual(group['now'], 'REJECT')
        declaration(version.removeprefix('v'))
        self.assertEqual(expect(200, previous=503), (None, first.headers['etag']))
        self.assertEqual(expect(304), (first.headers['etag'], first.headers['etag']))
        self.assertCountEqual(controller.provider_ids(), [row['name'][5:] for row in initial])
        row = self.panel(key)
        position = row['members'].index(self.entries[1]['id'][-10:]) + 1
        self.compose(key, row['revision'], [position], 1)
        prior, changed = expect(200, previous=304)
        self.assertEqual(prior, first.headers['etag'])
        self.assertNotEqual(prior, changed)
        self.assertEqual(expect(304), (changed, changed))
        retained = next(row['name'][5:] for row in initial if row['server'] == countries.HOSTS[1])
        self.assertEqual(controller.provider_ids(), (retained,))
        self.post('revoke', id=key, confirm=True)
        self.assertEqual(expect(404, previous=304), (changed, None))
        # Already downloaded exits can survive revocation.
        self.assertEqual(controller.provider_ids(), (retained,))
        lab._stop(child)
        log.seek(0)
        self.assertFalse(b'pwg_' in log.read())
        self.assertEqual(self.remote.get(other).status_code, 200)
