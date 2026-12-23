"""Owner diagnostics through the desktop and recipient routes, synthetic accounts only."""
import json
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.sharing import server as vpn_subscription
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.sharing import test_client_version175 as simulated
from tests.vpn import test_subscription_client151 as loopback


class DeviceRequests(unittest.TestCase):
    setUp = loopback.SubscriptionClient.setUp
    start = loopback.SubscriptionClient.start
    grant = loopback.SubscriptionClient.grant
    post = loopback.SubscriptionClient.post
    claim = loopback.SubscriptionClient.claim
    record = loopback.SubscriptionClient.record
    activate = loopback.SubscriptionClient.activate

    def panel(self, action='refresh-status', **values):
        # Wait for the HTTP write to finish before the nonblocking owner snapshot.
        self.preview.subscriptions.status()
        reply = self.owner.post('/api/grants-panel', json=dict(action=action, **values))
        self.assertEqual(reply.status_code, 200, reply.json().get('code'))
        for marker in ('fixture-login-', 'fixture-password-', 'acc_', 'pwg_', 'https://',
                       '127.0.0.1', 'agent-secret', 'header-secret', 'shop.invalid'):
            self.assertNotIn(marker, reply.text)
        return reply.json()

    def test_owner_repairs_declaration_retries_then_revokes_just_one_link(self):
        key, url = self.activate(destination_policy={'schema': 1, 'rules': [
            {'match': 'shop.invalid', 'action': 'allow'}]})
        other, second = self.activate()

        def row(device):
            return next(r for r in self.panel()['rows'] if r['id'] == device)

        def edit(revision, version):
            client = dict(program='mihomo', minimum='1.20.0', version=version)
            return self.panel('client-save', id=key, revision=revision, confirm=True, client=client)['row']

        self.assertIsNone(edit(0, '1.20.1')['attempt'])
        initial = self.remote.get(url, headers={'User-Agent': 'agent-secret', 'X-Test': 'header-secret'})
        self.assertEqual(initial.status_code, 200)
        tag = initial.headers['etag']
        sent = row(key)['attempt']
        self.assertEqual((sent['reason'], sent['http'], sent['number']), ('sent', 200, 1))
        self.assertEqual(edit(1, '1.19.98')['attempt'], sent)
        denied = self.remote.get(url, headers={'If-None-Match': tag, 'User-Agent': 'Mihomo/1.20.1'})
        self.assertEqual((denied.status_code, denied.content), (503, b''))
        self.assertNotIn('etag', denied.headers)
        self.assertNotIn('core_old', str(denied.headers))
        paused = row(key)['attempt']
        self.assertEqual((paused['reason'], paused['rollback_from'], paused['version'], paused['http']),
                         ('core_old', '1.20.1', '1.19.98', 503))
        self.assertIsNone(row(other)['attempt'])
        fixed = edit(2, '1.20.1')
        self.assertEqual(fixed['attempt'], paused)
        self.assertNotEqual(fixed['revision'], paused['revision'])
        self.assertTrue(fixed['pending'])
        self.assertEqual(self.remote.get(url, headers={'If-None-Match': tag}).status_code, 304)
        checked = row(key)
        attempt = checked['attempt']
        self.assertFalse(checked['pending'])
        self.assertEqual((attempt['reason'], attempt['http'], attempt['number']), ('not_modified', 304, 3))
        self.assertNotIn(tag.strip('"'), json.dumps(checked))
        denied = self.owner.post('/api/grants-panel', headers={'X-Workbench-Token': ''},
                                 json={'action': 'refresh-status'})
        self.assertEqual(denied.status_code, 403)

        review = self.panel('preview', operation='revoke-batch', ids=[key], reason='owner')
        self.assertEqual([r['id'] for r in review['rows']], [key])
        self.assertTrue(self.panel('apply', ticket=review['ticket'], confirm=True)['applied'])
        self.assertEqual(self.remote.get(url).status_code, 404)
        ended, = self.panel()['history']
        self.assertEqual(ended, dict(id=key, kind='clash', attempt=attempt, state='revoked'))
        self.assertEqual(self.remote.get(second).status_code, 200)
        self.assertEqual(row(other)['attempt']['number'], 1)


class Refusals(unittest.TestCase):
    setUp = simulated.DeviceVersions.setUp
    make = simulated.DeviceVersions.make
    code = simulated.DeviceVersions.code
    record = simulated.DeviceVersions.record
    offer = simulated.DeviceVersions.offer
    activate = simulated.DeviceVersions.activate
    get = simulated.DeviceVersions.get
    edit = simulated.DeviceVersions.edit
    panel = simulated.DeviceVersions.panel

    def result(self, key):
        data = self.panel()
        return next(r for r in data['rows'] + data['history'] if r['id'] == key)['attempt']

    def test_known_link_only_and_limit_without_an_authorization(self):
        self.offer('clash')
        key, url = self.activate('links')
        self.assertFalse(self.panel()['rows'])
        self.assertEqual(len(self.panel()['history']), 1)
        self.assertEqual(self.get(url)[0], 200)
        for _ in range(vpn_subscription.FAIL_LIMIT):
            self.assertEqual(self.get(url[:-2] + '??')[0], 404)
        # Malformed paths never reach the shared refusal counter.
        self.assertEqual(self.result(key)['number'], 1)
        unknown = url.rsplit('/', 1)[0] + '/pwg_' + 'a' * 43
        for _ in range(vpn_subscription.FAIL_LIMIT):
            self.assertEqual(self.get(unknown)[0], 404)
        with patch.object(self.subs._store, 'authorize') as authorize:
            self.assertEqual(self.get(url)[0], 429)
            authorize.assert_not_called()
        self.assertEqual(self.result(key)['reason'], 'limited')
        self.ticks.value += vpn_subscription.FAIL_WINDOW
        self.assertEqual(self.get(url)[0], 200)
        self.assertEqual(self.result(key)['number'], 3)
        self.assertEqual(self.code(self.edit, key, 0, 'off'), 'not_active')

    def test_expiry_stale_checks_changed_permissions_and_missing_format(self):
        key, url = self.activate('clash')
        self.now += 3601
        self.assertEqual(self.get(url)[0], 404)
        self.assertEqual(self.result(key)['reason'], 'expired')
        self.assertEqual(self.panel()['history'][0]['state'], 'expired')
        self.record(self.items[0])
        key, url = self.activate('sing-box')
        self.now += vpn_subscription.MAX_AGE
        self.assertEqual(self.get(url)[0], 404)
        self.assertEqual(self.result(key)['reason'], 'stale_checks')
        self.record(self.items[0])
        self.assertEqual(self.get(url)[0], 404)
        self.assertEqual(self.result(key)['number'], 1)
        for code, reason in [('invalid_policy', 'access_conflict'), ('incompatible_target', 'no_format')]:
            key, url = self.activate('clash')
            with patch.object(self.subs, '_render', side_effect=VpnError(code)):
                status, headers, body = self.get(url, '*')
            self.assertEqual((status, body), (404, b''))
            self.assertNotIn(reason, str(headers))
            self.assertEqual(self.result(key)['reason'], reason)
        self.assertFalse(self.panel()['rows'])

    def test_core_and_selection_conflict_use_the_settings_at_request_start(self):
        key, url = self.activate('sing-box')
        policy = dict(program='sing-box', minimum='1.11.0', version=None)
        for i, (version, reason) in enumerate([(None, 'core_unknown'), ('1.15.1', 'core_unverified')]):
            self.edit(key, i, dict(policy, version=version))
            self.assertEqual(self.get(url)[0], 503)
            self.assertEqual(self.result(key)['reason'], reason)
        self.edit(key, 2, dict(policy, version='1.15.0'))
        with patch.object(self.subs, '_device_traffic', lambda _: self.edit(key, 3, policy)):
            self.assertEqual(self.get(url)[0], 503)
        self.assertEqual(self.result(key)['reason'], 'selection_conflict')
        self.assertEqual(self.result(key)['version'], '1.15.0')
        self.assertEqual(self.get(url)[0], 503)
        self.assertEqual(self.result(key)['reason'], 'core_unknown')
