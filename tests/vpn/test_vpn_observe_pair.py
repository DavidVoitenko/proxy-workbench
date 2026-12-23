"""One approved pair. No system profiles, resolver, observer or live addresses."""
from contextlib import nullcontext
import json
import os
import sys
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import host_vpn, host_vpn_panel
from proxy_workbench.vpn.macos import host_vpn as host_vpn_macos
from proxy_workbench.sites import observe_panel as panel
from proxy_workbench.vpn.wireguard import register as wireguard_register
from proxy_workbench.vpn import leaks, observe as observer, observe_pair as paired
from proxy_workbench.vpn.linux.host_vpn import Identity, Profile, Session
from proxy_workbench.vpn.wake import DeliveryGuard


UUID = '00000000-0000-0000-0000-000000000001'
ORIGIN = 'https://owner.example.com'


class ObservationPair(unittest.TestCase):
    def setUp(self):
        self.guard = DeliveryGuard()
        self.app = SimpleNamespace(mutex=threading.Lock(), _gui_port=1234,
                                   vpn_preview=SimpleNamespace(delivery=self.guard, closed=False))
        self.now = 1800000000
        self.policy = json.dumps(dict(version=1, revision=3, device_id='device', run_id='trial',
                                      valid_from=self.now - 10, valid_until=self.now + 240,
                                      expected={'ipv4': ['198.51.100.2']}))
        self.enterContext(patch.dict(os.environ, PROXY_WORKBENCH_HOST_VPN='1'))
        self.enterContext(patch.object(sys, 'platform', 'linux'))
        clock = SimpleNamespace(time=lambda: self.now, monotonic=lambda: self.now)
        for module in (panel, paired, leaks, observer):
            self.enterContext(patch.object(module, 'time', clock))
        # Live policy admission rejects documentation ranges. Substitute only
        # that admission step for these in-memory, synthetic fixtures.
        self.enterContext(patch.object(leaks, 'observation_policy', leaks._decode))
        self.manager = self.enterContext(patch.object(paired, 'NetworkManager')).return_value
        self.manager.identity = Identity('a' * 32, ':1.23')
        profile = Profile(UUID, 'vpn', '/org/freedesktop/NetworkManager/Settings/1')
        self.activation = Session(self.manager.identity, profile, '/org/freedesktop/NetworkManager/ActiveConnection/1')
        self.manager.profiles.return_value = {UUID: profile}
        self.manager.profile_version.return_value = 1
        self.manager.active.return_value = ({}, 0)
        self.enterContext(patch.object(host_vpn, '_runtime', side_effect=lambda *, create: nullcontext(None)))
        self.saved = self.enterContext(patch.object(host_vpn, '_load', return_value=None))
        self.resolve = self.enterContext(patch.object(observer, '_resolve', return_value={'ipv4': '192.0.2.1'}))
        self.dns = self.enterContext(patch.object(observer.socket, 'getaddrinfo', return_value=[]))
        self.https = self.enterContext(patch.object(observer, '_request', return_value=('192.0.2.1', [])))
        self.ticket = None
        self.addCleanup(self.post, 'reset')

    def post(self, action, **data):
        if action in ('review', 'pair-review'):
            data.update(origin=ORIGIN, policy=self.policy)
        else:
            data['ticket'] = self.ticket
        if action in ('before', 'after', 'pair-before', 'pair-after'):
            data['tab'] = dict(captured_at=self.now, state='partial', ipv4=0, ipv6=0,
                               comparison={'ipv4': 'rtcUnknown', 'ipv6': 'rtcUnknown'})
        return panel.handler(self.app, dict(action=action, **data))

    def review(self):
        result = self.post('pair-review', uuid=UUID)
        self.assertTrue(result['ok'], result)
        self.ticket = result['ticket']
        self.assertEqual(result['until'], self.now + 120)
        self.resolve.assert_not_called()

    def baseline(self):
        self.review()
        result = self.post('pair-before', uuid=UUID, origin=ORIGIN, confirm_pair=True)
        self.assertTrue(result['ok'], result)
        self.now += 2
        self.https.return_value = ('198.51.100.2', [])

    def connected(self):
        self.manager.active.return_value = ({self.activation: 'activated'}, 0)
        self.saved.return_value = self.activation

    def test_exact_consent_and_no_replay(self):
        self.review()
        for change in (dict(confirm_pair=1), dict(uuid='other'), dict(origin='https://other.example.com'),
                       dict(external='{}')):
            data = dict(uuid=UUID, origin=ORIGIN, confirm_pair=True)
            data.update(change)
            self.assertFalse(self.post('pair-before', **data)['ok'])
        self.assertFalse(self.post('before', confirm=True, external=None)['ok'])
        self.assertFalse(self.post('pair-ready')['ok'])
        self.baseline()
        self.connected()
        self.assertFalse(self.post('pair-after')['ok'])
        self.assertTrue(self.post('pair-ready')['ok'])
        self.assertFalse(self.post('pair-ready')['ok'])
        result = self.post('pair-after')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['report']['verdict'], 'incomplete')
        self.assertNotIn('display', result)
        self.assertFalse(self.post('pair-after')['ok'])
        for value in (UUID, ORIGIN, '198.51.100.2', '192.0.2.1', self.ticket, 'trial'):
            self.assertNotIn(value, json.dumps(result))
        self.assertEqual(self.dns.call_count, 2)
        self.assertEqual(self.https.call_count, 2)
        self.assertTrue(all(call.args[0] == ORIGIN for call in self.https.call_args_list))
        self.manager.activate.assert_not_called()
        self.manager.deactivate.assert_not_called()

    def test_no_second_measurement_without_unambiguous_ownership(self):
        for state in ('inactive', 'activating', 'external', 'other', 'revision', 'stale', 'reset',
                      'network', 'sleep', 'wake', 'vault-lock', 'lan', 'timeout'):
            with self.subTest(state=state):
                self.manager.active.return_value = ({}, 0)
                self.manager.profile_version.return_value = 1
                self.saved.return_value = None
                self.app.gateway = None
                self.resolve.reset_mock()
                self.guard = self.app.vpn_preview.delivery = DeliveryGuard()
                self.baseline()
                if state != 'inactive':
                    self.connected()
                if state == 'activating':
                    self.manager.active.return_value = ({self.activation: 'activating'}, 0)
                if state == 'external':
                    self.saved.return_value = None
                if state == 'other':
                    self.manager.active.return_value = ({self.activation: 'activated'}, 1)
                if state == 'revision':
                    self.manager.profile_version.return_value = 2
                if state == 'stale':
                    self.app._host_vpn_generation = 1
                if state == 'reset':
                    self.post('reset')
                if state in ('network', 'sleep', 'wake', 'vault-lock'):
                    self.guard.interrupt(state, lambda **kwargs: None)
                if state == 'lan':
                    self.app.gateway = SimpleNamespace(listen_host='127.0.0.1', lan=True)
                if state == 'timeout':
                    self.now += 120
                self.assertFalse(self.post('pair-ready')['ok'])
                self.assertFalse(self.post('pair-after')['ok'])
                self.assertEqual(self.resolve.call_count, 1)

    def saved_wireguard(self):
        profile = Profile(UUID, 'wireguard', self.activation.profile.path)
        self.activation = Session(self.manager.identity, profile, self.activation.path)
        self.manager.profiles.return_value = {UUID: profile}
        self.manager.active.return_value = ({}, 0)
        self.manager.profile_version.return_value = 1
        self.saved.return_value = None
        self.guard = self.app.vpn_preview.delivery = DeliveryGuard()
        self.https.reset_mock()
        self.https.return_value = ('192.0.2.1', [])
        self.resolve.reset_mock()
        self.baseline()

    def apply_connection(self, settings, version=2):
        def save(directory, session):
            self.assertEqual(session, self.activation)
            self.manager.profile_version.return_value = version
            self.connected()

        self.manager.activate.return_value = self.activation
        self.manager.wait.return_value = 'activated'
        with patch.object(host_vpn_panel, '_now', return_value=self.now), \
                patch.object(host_vpn_panel, 'NetworkManager', return_value=self.manager), \
                patch.object(host_vpn, '_save', side_effect=save), \
                patch.object(wireguard_register, 'registration_settings', side_effect=settings) as read:
            operation = dict(operation='connect', uuid=UUID)
            preview = host_vpn_panel.handler(self.app, dict(action='preview', **operation))
            self.assertTrue(preview['ok'], preview)
            read.assert_not_called()
            result = host_vpn_panel.handler(self.app, dict(action='apply', **operation, confirm=True,
                                                          confirmation=preview['confirmation']))
            self.assertTrue(result['ok'], result)
            self.assertEqual(result['state'], 'activated')
            self.manager.deactivate.assert_not_called()
            return read

    def test_saved_wireguard_revision_advances_only_during_confirmed_activation(self):
        self.saved_wireguard()
        data = {'wireguard': {'peer-routes': True}}
        read = self.apply_connection([(data, None), (data, self.now)])
        self.assertEqual(read.call_count, 2)
        self.manager.activate.assert_called_once_with(self.activation.profile, version=1)
        self.assertTrue(self.post('pair-ready')['ok'])
        result = self.post('pair-after')
        self.assertTrue(result['ok'], result)
        self.assertEqual(self.https.call_count, 2)
        self.assertNotIn('peer-routes', json.dumps(result))

    def test_no_assumption_of_activation_from_a_revision_increment(self):
        for case in ('no-panel', 'changed-before', 'changed-during', 'changed-after', 'jump',
                     'no-time', 'stale-time', 'future-time', 'no-bindings', 'read-error',
                     'new-receipt', 'new-network'):
            with self.subTest(case=case):
                self.saved_wireguard()
                if case == 'no-panel':
                    self.connected()
                    self.manager.profile_version.return_value = 2
                else:
                    if case == 'changed-before':
                        self.manager.profile_version.return_value = 2
                    stamp = {'no-time': None, 'stale-time': self.now - 1, 'future-time': self.now + 1}.get(case, self.now)
                    settings = [({'mtu': 1400}, None), ({'mtu': 1300 if case == 'changed-during' else 1400}, stamp)]
                    if case in ('no-bindings', 'read-error'):
                        settings[int(case == 'read-error')] = ValueError('unavailable')
                    self.apply_connection(settings, 3 if case in ('jump', 'changed-before') else 2)
                    if case == 'new-receipt':
                        self.activation = Session(self.manager.identity, self.activation.profile, self.activation.path + '1')
                        self.connected()
                    if case == 'new-network':
                        self.guard.interrupt('network', lambda **kwargs: None)
                if case == 'changed-after':
                    self.assertTrue(self.post('pair-ready')['ok'])
                    self.manager.profile_version.return_value = 3
                else:
                    self.assertFalse(self.post('pair-ready')['ok'])
                self.assertFalse(self.post('pair-after')['ok'])
                self.assertEqual(self.https.call_count, 1)
                self.assertEqual(self.saved.return_value, self.activation)

    def test_revision_change_during_live_state_check_stops_capture(self):
        self.saved_wireguard()
        self.apply_connection([({}, None), ({}, self.now)])
        self.manager.profile_version.side_effect = [2, 3]
        self.assertFalse(self.post('pair-ready')['ok'])
        self.assertFalse(self.post('pair-after')['ok'])
        self.assertEqual(self.https.call_count, 1)

    def test_unchanged_version_needs_no_optional_bindings(self):
        self.saved_wireguard()
        self.apply_connection(ImportError(), version=1)
        self.assertTrue(self.post('pair-ready')['ok'])
        self.assertTrue(self.post('pair-after')['ok'])

    def test_reset_after_dns_stops_https(self):
        self.baseline()
        self.connected()
        self.assertTrue(self.post('pair-ready')['ok'])
        self.dns.side_effect = lambda *args: self.post('reset')
        self.assertFalse(self.post('pair-after')['ok'])
        self.assertEqual(self.https.call_count, 1)

    def test_replaced_activation_after_ready(self):
        self.baseline()
        self.connected()
        self.assertTrue(self.post('pair-ready')['ok'])
        self.activation = Session(self.manager.identity, self.activation.profile, self.activation.path + '1')
        self.connected()
        self.assertFalse(self.post('pair-after')['ok'])
        self.assertEqual(self.resolve.call_count, 1)

    def test_macos_revalidates_held_session(self):
        def snapshot(holder, operation='list', uuid=None):
            if operation == 'list':
                return dict(ownership='ok', active_profiles=1, profiles=[
                    dict(uuid=UUID, managed_by_workbench=True, state='activated')])
            return b'revision'
        with patch.object(sys, 'platform', 'darwin'), patch.object(host_vpn_macos, 'desktop_snapshot', snapshot):
            self.baseline()
            self.app._host_vpn_holder = SimpleNamespace(uuid=UUID, generation=0, revision=b'revision', stamp=1)
            self.assertTrue(self.post('pair-ready')['ok'])
            self.app._host_vpn_holder.stamp = 2
            self.assertFalse(self.post('pair-after')['ok'])
            self.assertEqual(self.resolve.call_count, 1)

    def test_local_display_consent_is_bound_at_review_and_never_part_of_the_export(self):
        for value in (1, 'yes', None):
            self.assertFalse(self.post('review', display_addresses=value)['ok'])
        self.ticket = self.post('review')['ticket']
        self.assertFalse(self.post('before', confirm=True, external=None, display_addresses=True)['ok'])
        self.ticket = self.post('review', display_addresses=True)['ticket']
        first = self.post('before', confirm=True, external=None)
        self.assertTrue(first['ok'])
        self.assertNotIn('display', first)
        self.now += 2
        self.https.return_value = ('198.51.100.2', [])
        second = self.post('after', confirm=True, external=None)
        self.assertTrue(second['ok'], second)
        self.assertEqual(second['display']['before']['ipv4'], ['192.0.2.1'])
        self.assertEqual(second['display']['after']['ipv4'], ['198.51.100.2'])
        self.assertEqual(second['display']['before']['webrtc'], [])
        for marker in ('192.0.2.1', '198.51.100.2', self.ticket, UUID, ORIGIN):
            self.assertNotIn(marker, json.dumps(second['report']))
        self.assertFalse(self.post('after', confirm=True, external=None)['ok'])

    def test_manual_still_requires_both_confirmations(self):
        self.ticket = self.post('review')['ticket']
        self.assertTrue(self.post('before', confirm=True, external=None)['ok'])
        self.now += 2
        self.assertFalse(self.post('pair-ready')['ok'])
        self.assertFalse(self.post('pair-after')['ok'])
        self.assertFalse(self.post('after', confirm=False, external=None)['ok'])
        self.assertTrue(self.post('after', confirm=True, external=None)['ok'])
        self.manager.active.assert_not_called()
