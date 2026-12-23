"""CLI through the Linux adapter with synthetic Gio, nmcli and D-Bus only."""
from contextlib import ExitStack, nullcontext, redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.vpn import host_vpn
from proxy_workbench.vpn.linux import host_vpn as nm
from proxy_workbench.vpn.wireguard import register
from proxy_workbench.vpn.wireguard import service
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.wireguard.test_wireguard_profile import Case, conf, PEER_PUBLIC, PRIVATE

BUS = 'c' * 32
OWNER = ':1.23'
SETTINGS = nm._ROOT + '/Settings/7'
ACTIVE = nm._ROOT + '/ActiveConnection/19'


class FakeManager(nm.NetworkManager):
    def __init__(self, *, change_guard=nullcontext):
        self.identity = nm._identity()
        self._change_guard = change_guard


@unittest.skipUnless(os.name == 'posix', 'private POSIX runtime')
class WireGuardService(Case):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        stack.enter_context(patch.dict(os.environ, XDG_RUNTIME_DIR=str(self.root)))
        self.source = self.root / 'client.conf'
        self.source.write_text(conf(), encoding='ascii')
        self.source.chmod(0o600)
        self.runtime = self.root / 'proxy-workbench-host-vpn'
        self.identity = nm.Identity(BUS, OWNER)
        self.flags, self.revision = 1, 42
        self.profile, self.kind = SETTINGS, 'wireguard'
        self.devices, self.sessions, self.changes = [], {}, []
        self.failure = None
        self.gio, glib = Mock(), Mock()
        self.gio.DBusConnectionFlags.AUTHENTICATION_CLIENT = 1
        self.gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION = 2
        glib.Variant.side_effect = lambda signature, value: value
        bus = self.gio.DBusConnection.new_for_address_sync.return_value
        bus.call_sync.side_effect = self.register_bus
        stack.enter_context(patch.object(register, '_bindings', return_value=(self.gio, glib, Mock())))
        stack.enter_context(patch.object(register, '_serialize', return_value=Mock()))
        stack.enter_context(patch.object(register, '_local_user', return_value='alice'))
        stack.enter_context(patch.object(service, 'NetworkManager', FakeManager))
        stack.enter_context(patch.object(nm, '_identity', side_effect=lambda: self.identity))
        stack.enter_context(patch.object(nm, '_run', side_effect=self.rows))
        stack.enter_context(patch.object(nm, '_bus', side_effect=self.bus))
        self.uuid = '00000000-0000-4000-8000-000000000001'

    def register_bus(self, dest, path, interface, method, params, *_):
        name = 'pwbwg-' + self.uuid.replace('-', '')[:9]
        settings = {
            'connection': {'uuid': self.uuid, 'type': 'wireguard', 'id': name, 'interface-name': name,
                           'autoconnect': False, 'permissions': ['user:alice:']},
            'wireguard': {'peers': [{'public-key': PEER_PUBLIC, 'endpoint': 'vpn-node.example:51820',
                                     'allowed-ips': ['10.66.0.0/24', 'fd00:66::/64'], 'persistent-keepalive': 25}]},
            'ipv4': {'method': 'manual', 'address-data': [{'address': '10.66.0.2', 'prefix': 32}],
                     'dns-data': ['10.66.0.1']},
            'ipv6': {'method': 'manual', 'address-data': [{'address': 'fd00:66::2', 'prefix': 128}]},
        }
        if self.sessions and self.failure in ('revision', 'settings', 'revision_jump', 'stale_time'):
            settings['connection']['timestamp'] = 1 if self.failure == 'stale_time' else int(service.time.time())
            if self.failure == 'settings':
                settings['ipv4']['dns-data'] = ['10.66.0.3']
        if method == 'Get':
            if params[1] == 'VersionId' and self.revision is None:
                raise RuntimeError(PRIVATE)
            value = (self.revision if params[1] == 'VersionId' else True,)
        else:
            value = {'GetId': (BUS,), 'GetNameOwner': (OWNER,), 'AddConnection2': (SETTINGS, {}),
                     'GetSettings': (settings,)}[method]
        return Mock(unpack=lambda: value)

    def rows(self, tool, *_):
        self.assertEqual(tool, 'nmcli')
        return f'{self.uuid}:{self.kind}:{self.profile}\n'

    def bus(self, operation, owner, path, interface, member, *args, **kwargs):
        self.assertEqual(owner, self.identity.owner)
        if kwargs.get('changing'):
            self.changes.append((member, args[1]))
            if member == 'ActivateConnection':
                self.sessions[ACTIVE] = (self.uuid, SETTINGS, 2)
                if self.failure in ('revision', 'settings', 'revision_jump', 'stale_time'):
                    self.revision += 2 if self.failure == 'revision_jump' else 1
                if self.failure == 'unknown':
                    raise VpnError('outcome_unknown')
                if self.failure == 'late_conflict':
                    self.sessions[ACTIVE + '1'] = (self.uuid, SETTINGS, 2)
                return ACTIVE
            self.assertEqual(member, 'DeactivateConnection')
            if self.failure == 'stop':
                raise VpnError('outcome_unknown')
            del self.sessions[args[1]]
            return
        if path in self.sessions:
            uuid, profile, state = self.sessions[path]
            return {'Type': 'wireguard', 'State': state, 'Uuid': uuid, 'Connection': profile}[member]
        return {'GetConnectionByUuid': self.profile, 'Flags': self.flags, 'VersionId': self.revision,
                'Devices': self.devices, 'Interface': 'pwbwg-' + self.uuid.replace('-', '')[:9],
                'ActiveConnections': list(self.sessions)}[member]

    def cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = __main__.main(['wireguard-profile', *args])
        self.assertEqual(err.getvalue(), '')
        self.assertClean(out.getvalue())
        result = json.loads(out.getvalue())
        self.assertEqual(status, 0 if result['ok'] else 1)
        return result

    def register(self):
        command = ['--conf', str(self.source), '--register-nm']
        preview = self.cli(*command)
        self.uuid = preview['uuid']
        result = self.cli(*command, '--confirm', preview['register_preview'])
        self.assertEqual(result['code'], 'profile_registered')
        self.assertEqual(self.changes, [])
        self.marker = self.runtime / ('wireguard-used-' + self.uuid.replace('-', ''))
        self.assertClean(self.marker.read_text())
        self.assertFalse(result['activation_requested'])
        return result

    def action(self, operation='connect', confirm=None):
        extra = ['--confirm', confirm] if confirm is not None else []
        return self.cli('--' + operation + '-nm', self.uuid, *extra)

    def start(self):
        self.assertTrue(self.register()['service_available'])
        token = self.action()['service_preview']
        self.assertEqual(self.changes, [])
        self.assertEqual(self.action(confirm=token)['state'], 'activated')
        self.assertTrue(host_vpn._inspect(FakeManager(), self.uuid)['profiles'][0]['managed_by_workbench'])
        return token

    def test_round_trip_with_two_distinct_single_use_confirmations(self):
        token = self.start()
        self.assertEqual(self.action('disconnect', token)['code'], 'preview_changed')
        stop = self.action('disconnect')['service_preview']
        result = self.action('disconnect', stop)
        self.assertEqual(result['state'], 'deactivated')
        self.assertFalse(result['managed_by_workbench'])
        self.assertEqual(self.action(confirm=token)['code'], 'confirmation_used')
        self.assertEqual(self.changes, [('ActivateConnection', SETTINGS), ('DeactivateConnection', ACTIVE)])
        self.assertFalse((self.runtime / 'activation.json').exists())
        self.assertTrue(self.marker.exists())

    def test_nm_activation_revision_preserves_exact_ownership_and_expires_previous_reviews(self):
        self.failure = 'revision'
        token = self.start()
        self.assertEqual(json.loads(self.marker.read_text())['version'], 43)
        self.assertClean(self.marker.read_text())
        stop = self.action('disconnect')['service_preview']
        self.assertEqual(self.action('disconnect', stop)['code'], 'disconnected')
        self.assertEqual(self.action(confirm=token)['code'], 'preview_changed')
        self.assertEqual(self.action(confirm=self.action()['service_preview'])['code'], 'connected')
        self.assertEqual(json.loads(self.marker.read_text())['version'], 44)
        self.assertEqual(self.action('disconnect', stop)['code'], 'preview_changed')

    def test_activation_revision_rejects_dns_edit_or_multiple_changes(self):
        for self.failure in ('settings', 'revision_jump', 'stale_time'):
            with self.subTest(self.failure):
                self.changes.clear()
                self.register()
                old = self.marker.read_bytes()
                self.assertEqual(self.action(confirm=self.action()['service_preview'])['code'],
                                 'activation_rolled_back')
                self.assertEqual(self.changes, [('ActivateConnection', SETTINGS), ('DeactivateConnection', ACTIVE)])
                self.assertEqual(self.marker.read_bytes(), old)
                self.assertFalse((self.runtime / 'activation.json').exists())

    def test_failed_registration_refresh_keeps_old_marker_and_rolls_back(self):
        self.register()
        old = self.marker.read_bytes()
        self.failure = 'revision'
        with patch.object(service, 'record_registration', side_effect=OSError(PRIVATE)):
            self.assertEqual(self.action(confirm=self.action()['service_preview'])['code'],
                             'activation_rolled_back')
        self.assertEqual(self.marker.read_bytes(), old)
        self.assertEqual(list(self.runtime.glob('.new-*')), [])
        self.assertEqual(self.changes[-1], ('DeactivateConnection', ACTIVE))

    def test_elevated_execution_refused_before_lookup(self):
        with patch.object(service, 'NetworkManager', nm.NetworkManager), patch.object(nm.sys, 'platform', 'linux'), \
                patch.object(nm.os, 'getuid', return_value=0), patch.object(nm.os, 'geteuid', return_value=0):
            self.assertEqual(self.action()['code'], 'ordinary_user_required')
            nm._identity.assert_not_called()

    def test_no_registration_or_old_marker(self):
        self.assertEqual(self.action()['code'], 'not_owned')
        self.revision = None
        self.assertFalse(self.register()['service_available'])
        self.assertEqual(self.action()['code'], 'invalid_receipt')
        self.assertEqual(self.changes, [])

    def test_untrusted_registration_and_invalid_commands(self):
        self.register()
        self.marker.chmod(0o644)
        self.assertEqual(self.action()['code'], 'invalid_receipt')
        for args in (['--stdin'], ['--register-nm'], ['--connect-nm', self.uuid],
                     ['--confirm', PRIVATE, '--confirm', PRIVATE], ['--disconnect-nm', self.uuid]):
            err = io.StringIO()
            with redirect_stderr(err), self.assertRaises(SystemExit) as exc:
                __main__.main(['wireguard-profile', '--connect-nm', self.uuid, *args])
            self.assertEqual(exc.exception.code, 2)
            self.assertClean(err.getvalue())
        self.assertEqual(self.changes, [])

    def test_preexisting_profiles_and_tunnel_conflicts(self):
        self.register()
        with self.assertRaisesRegex(VpnError, 'temporary_profile'):
            FakeManager().activate(nm.Profile(self.uuid, 'wireguard', SETTINGS))
        self.devices = ['/org/freedesktop/NetworkManager/Devices/1']
        self.assertEqual(self.action()['code'], 'tunnel_conflict')
        self.devices = []
        self.sessions[ACTIVE] = (self.uuid, SETTINGS, 1)
        self.assertEqual(self.action()['code'], 'already_active')
        self.assertEqual(self.action('disconnect')['code'], 'not_owned')
        self.sessions[ACTIVE] = ('00000000-0000-4000-8000-000000000002', SETTINGS + '1', 2)
        self.assertEqual(self.action()['code'], 'tunnel_conflict')
        self.assertEqual(self.changes, [])

    def test_changed_review_and_expiry(self):
        self.register()
        preview = self.action()
        token = preview['service_preview']
        with patch.object(service.time, 'time', return_value=preview['expires_at']):
            self.assertEqual(self.action(confirm=token)['code'], 'preview_expired')
        with patch.object(service.time, 'time', side_effect=[preview['expires_at'] - 1] * 2 + [preview['expires_at']]):
            self.assertEqual(self.action(confirm=token)['code'], 'preview_expired')
        for field, value in [('flags', 0), ('flags', 3), ('revision', 43), ('kind', 'vpn'),
                             ('profile', SETTINGS + '1'), ('identity', nm.Identity(BUS, ':1.24'))]:
            with self.subTest(field=field), patch.object(self, field, value):
                self.assertFalse(self.action(confirm=token)['ok'])
        self.assertEqual(self.changes, [])

    def test_stop_rechecks_registration(self):
        self.start()
        stop = self.action('disconnect')['service_preview']
        self.revision += 1
        self.assertEqual(self.action('disconnect', stop)['code'], 'state_changed')
        self.assertEqual(self.changes, [('ActivateConnection', SETTINGS)])

    def test_stop_does_not_follow_replacement(self):
        self.start()
        stop = self.action('disconnect')['service_preview']
        self.sessions[ACTIVE + '1'] = self.sessions.pop(ACTIVE)
        self.assertEqual(self.action('disconnect', stop)['code'], 'state_changed')
        self.assertEqual(self.changes, [('ActivateConnection', SETTINGS)])

    def test_old_stop_token_rejected_after_new_workbench_activation(self):
        self.start()
        stop = self.action('disconnect')['service_preview']
        self.sessions[ACTIVE + '1'] = self.sessions.pop(ACTIVE)
        with host_vpn._runtime(create=True) as directory:
            saved = host_vpn._load(directory)
            host_vpn._save(directory, nm.Session(saved.manager, saved.profile, ACTIVE + '1'))
        self.assertEqual(self.action('disconnect', stop)['code'], 'preview_changed')
        self.assertEqual(self.changes, [('ActivateConnection', SETTINGS)])

    def test_lost_reply_never_guesses_or_rolls_back_by_uuid(self):
        self.register()
        self.failure = 'unknown'
        self.assertEqual(self.action(confirm=self.action()['service_preview'])['code'], 'outcome_unknown')
        self.assertEqual(self.action('disconnect')['code'], 'not_owned')
        self.assertEqual(self.changes, [('ActivateConnection', SETTINGS)])

    def test_conflict_after_activation_only_rolls_back_own_object(self):
        self.register()
        self.failure = 'late_conflict'
        self.assertEqual(self.action(confirm=self.action()['service_preview'])['code'], 'activation_rolled_back')
        self.assertEqual(list(self.sessions), [ACTIVE + '1'])
        self.assertEqual(self.changes[-1], ('DeactivateConnection', ACTIVE))

    def test_failed_storage_rolls_back(self):
        self.register()
        with patch.object(host_vpn, '_save', side_effect=OSError(PRIVATE)):
            self.assertEqual(self.action(confirm=self.action()['service_preview'])['code'], 'activation_rolled_back')
        self.assertEqual(self.sessions, {})

    def test_timeout_and_unconfirmed_stop_preserve_receipt(self):
        self.register()
        self.failure = 'stop'
        with patch.object(FakeManager, 'wait', side_effect=VpnError('connect_pending')):
            self.assertEqual(self.action(confirm=self.action()['service_preview'])['code'], 'rollback_unconfirmed')
        self.assertTrue((self.runtime / 'activation.json').exists())
        self.failure = None
        stop = self.action('disconnect')['service_preview']
        self.assertEqual(self.action('disconnect', stop)['state'], 'deactivated')
