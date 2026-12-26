"""No native libraries, system settings or platform processes are used in these tests."""
import contextlib
from dataclasses import replace
import importlib
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base import paths
from proxy_workbench.network import system_proxy as sp, system_proxy_macos as mac
from tests.support.offline_guard import offline_network
from tests.network.test_system_proxy import HEALTHY, PORT, Stop


TARGET = sp.MacOS.target(PORT)
ORIGINAL = dict(HTTPEnable=0, HTTPSEnable=0, ExceptionsList=['one.invalid'], FTPPassive=1)


def networksetup(arguments, fields):
    """What networksetup 1.8.4 stores, read from its disassembly. One run is one commit."""
    option, name, *values = arguments
    scheme = {'-setwebproxy': 'HTTP', '-setsecurewebproxy': 'HTTPS'}[option.removesuffix('state')]
    if option.endswith('state'):
        return dict(fields, **{scheme + 'Enable': int(values[0].lower() != 'off')})
    host, port = values
    return dict(fields, **{scheme + 'Enable': 1, scheme + 'Proxy': '' if host.lower() == 'empty' else host,
                           scheme + 'Port': int(port)})


class NoKeys(dict):
    """An empty native dictionary is still an object, unlike NULL."""

    def __bool__(self):
        return True


class FakeSC:
    """Synthetic SC handles. Disk, staged edits and effective state are separate.

    `privileged` is a process that may lock the preferences, unlike a desktop
    application. `authorized` is a session created with a granted right.
    """

    def __init__(self):
        self.scope = 'service-a'
        self.interface = 'en0'
        self.disk = ORIGINAL.copy()
        self.live = self.disk.copy()
        self.staged = None
        self.extra_service = {}
        self.forced = set()
        self.writes = []
        self.locked = False
        self.busy = False
        self.after_lock = self.after_stage = self.before_apply = lambda: None
        self.commit_ok = True
        self.apply_failures = 0
        self.names = {self.scope: 'Wi-Fi', 'service-z': 'Thunderbolt Bridge'}
        self.privileged = True
        self.authorized = False
        self.connected = True

    def SCPreferencesCreate(self, *args):
        self.authorized = False
        return self

    def SCPreferencesCreateWithAuthorization(self, allocator, name, preferences, authorization):
        assert authorization == 'granted'
        self.authorized = True
        return self

    def CFRelease(self, ref):
        pass

    def SCPreferencesLock(self, prefs, wait):
        assert prefs is self and not wait and not self.locked
        if self.busy or not (self.privileged or self.authorized):
            return False
        self.locked = True
        self.after_lock()
        return True

    def SCPreferencesUnlock(self, prefs):
        assert self.locked
        self.locked = False
        return True

    def SCPreferencesSynchronize(self, prefs):
        assert self.locked
        self.staged = None

    def SCDynamicStoreCopyMultiple(self, store, keys, patterns):
        if not self.connected:
            return NoKeys()  # Without a network there is no primary service.
        return {key: dict(PrimaryService=self.scope, PrimaryInterface=self.interface) for key in keys}

    def SCPreferencesPathGetValue(self, prefs, path):
        return dict(Proxies=self.disk, **self.extra_service)

    def CFPreferencesAppValueIsForced(self, key, domain):
        return key in self.forced

    def SCNetworkServiceCopy(self, prefs, scope):
        assert scope == self.scope
        return self

    def SCNetworkSetCopyCurrent(self, prefs):
        return self

    def SCNetworkSetCopyServices(self, network_set):
        return list(self.names)

    def CFArrayGetCount(self, array):
        return len(array)

    def CFArrayGetValueAtIndex(self, array, index):
        return array[index]

    def SCNetworkServiceGetServiceID(self, service):
        return self.scope if service is self else service

    def SCNetworkServiceGetName(self, service):
        return self.names[self.scope if service is self else service]

    def SCNetworkServiceGetEnabled(self, service):
        return True

    def SCNetworkServiceGetInterface(self, service):
        return self

    def SCNetworkInterfaceGetBSDName(self, interface):
        return self.interface

    def SCNetworkServiceCopyProtocol(self, service, kind):
        assert kind == 'Proxies'
        return self

    def SCNetworkProtocolGetEnabled(self, protocol):
        return True

    def SCNetworkProtocolGetConfiguration(self, protocol):
        return self.disk

    def SCDynamicStoreCopyProxies(self, store):
        return self.live

    def CFDictionaryCreateMutableCopy(self, allocator, capacity, config):
        return config.copy()

    def CFDictionaryRemoveValue(self, config, key):
        config.pop(key, None)

    def CFDictionarySetValue(self, config, key, value):
        config[key] = value

    def SCNetworkProtocolSetConfiguration(self, protocol, config):
        assert self.locked
        self.staged = config
        self.after_stage()
        return True

    def SCPreferencesCommitChanges(self, prefs):
        assert self.locked
        if self.commit_ok:
            self.disk = self.staged
            self.writes.append(self.disk.copy())
        return self.commit_ok

    def SCPreferencesApplyChanges(self, prefs):
        assert self.locked
        self.before_apply()
        if self.apply_failures:
            self.apply_failures -= 1
            return False
        self.live = self.disk.copy()
        return True


class MacOSOperationsTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(mac.ct, 'CDLL', side_effect=AssertionError('unexpected native call')))
        self.api = FakeSC()
        self.enterContext(patch.object(mac, '_bindings', return_value=self.api))
        # Values in this fake are plain Python objects, never native pointers.
        for method in ('_cf', '_scalar', '_items'):
            self.enterContext(patch.object(mac._Native, method, lambda self, value: value))
        self.backend = mac.Operations()
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.switch = sp.Switch(folder, sp.MacOS, self.backend)
        self.addCleanup(self.assertUnlocked)

    def assertUnlocked(self):
        self.assertFalse(self.api.locked)

    def run_switch(self, during=lambda: None):
        self.switch.run(PORT, confirmed=True, stop=Stop(during), probe=lambda _: HEALTHY)

    def test_restore_keeps_foreign_exclusions_and_exact_absence(self):
        def during():
            self.assertTrue(self.switch.journal.is_file())
            self.assertEqual(self.backend.read().fields, TARGET)
            self.api.disk['ExceptionsList'] = ['two.invalid']
            self.api.live = self.api.disk.copy()

        self.run_switch(during)
        self.assertEqual(self.api.disk, dict(ORIGINAL, ExceptionsList=['two.invalid']))
        self.assertEqual(self.api.live, self.api.disk)
        self.assertEqual(len(self.api.writes), 2)
        self.assertFalse(self.switch.journal.exists())

    def test_reading_needs_no_lock_but_writing_does(self):
        self.api.privileged = False
        before = self.backend.read()
        self.assertEqual(before.fields, dict(HTTPEnable=0, HTTPSEnable=0))
        with self.assertRaisesRegex(sp.ProxyError, '^write_failed$'):
            self.backend.compare_exchange(before, TARGET)
        self.assertEqual(self.api.writes, [])

    def test_read_waits_for_a_late_route_but_not_for_another_setting(self):
        fresh = dict(ORIGINAL, **TARGET)
        self.api.disk = fresh
        with patch.object(mac.time, 'sleep', side_effect=lambda _: setattr(self.api, 'live', fresh)) as sleep:
            self.assertEqual(self.backend.read().fields, TARGET)
        sleep.assert_called_once()
        self.api.live = ORIGINAL.copy()

        def replaced(_):
            self.api.disk = self.api.live = dict(ORIGINAL, **sp.MacOS.target(PORT + 1))

        with patch.object(mac.time, 'sleep', side_effect=replaced), self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
            self.backend.read()

    def test_equal_settings_have_one_spelling(self):
        self.api.disk = dict(HTTPEnable=0, HTTPProxy='', HTTPPort=0, FTPPassive=1)
        self.api.live = dict(FTPPassive=1)
        self.assertEqual(self.backend.read().fields, dict(HTTPEnable=0, HTTPSEnable=0))
        self.api.disk = dict(HTTPEnable=1, HTTPProxy='', HTTPPort=0)
        with self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
            self.backend.read()

    def test_lock_contention_race_and_changed_scope_do_not_commit(self):
        before = self.backend.read()
        self.api.busy = True
        with self.assertRaises(sp.ProxyError):
            self.backend.compare_exchange(before, TARGET)
        self.api.busy = False
        self.api.after_lock = lambda: setattr(self.api, 'scope', 'service-b')
        self.assertFalse(self.backend.compare_exchange(before, TARGET))
        self.api.after_lock = lambda: None
        self.api.scope = before.scope
        self.api.after_stage = lambda: setattr(self.api, 'scope', 'service-c')
        self.assertFalse(self.backend.compare_exchange(before, TARGET))
        self.assertIsNone(self.api.staged)
        self.assertEqual(self.api.writes, [])

    def test_unknowns_flags_and_authentication_fail_closed(self):
        before = self.backend.read()
        for change in (dict(ProxyAutoConfigEnable=1), dict(ProxyAutoDiscoveryEnable=True),
                       dict(HTTPUser='PRIVATE'), dict(HTTPSPassword='PRIVATE'), dict(Managed=True),
                       dict(ProxyAutoConfigURLString='PRIVATE'), dict(HTTPEnable=1),
                       dict(HTTPProxy='secret@private.invalid'), dict(Unknown=123)):
            with self.subTest(field=next(iter(change))):
                self.api.disk = dict(ORIGINAL, **change)
                with self.assertRaisesRegex(sp.ProxyError, '^write_failed$'):
                    self.backend.compare_exchange(before, TARGET)
        self.api.disk = ORIGINAL.copy()
        self.api.forced.add('Proxies')
        with self.assertRaises(sp.ProxyError):
            self.backend.read()
        self.api.forced.clear()
        self.api.extra_service['PayloadUUID'] = 'PRIVATE'
        with self.assertRaises(sp.ProxyError):
            self.backend.read()
        self.api.extra_service.clear()
        self.api.live['__SCOPED__'] = {'en0': dict(ProxyAutoDiscoveryEnable=1)}
        with self.assertRaises(sp.ProxyError):
            self.backend.read()
        self.api.live = ORIGINAL.copy()
        for bad in (replace(before, authenticated=None), replace(before, managed=True),
                    replace(before, pac=0), replace(before, fields=dict(HTTPEnable=False))):
            with self.assertRaises(sp.ProxyError):
                self.backend.compare_exchange(bad, TARGET)
        self.assertFalse(self.api.writes)

    def test_a_second_active_network_does_not_block_the_primary_one(self):
        """macOS lists every active network here, for example Wi-Fi next to a dock with Ethernet."""
        def scoped(en0):
            return dict(en0, __SCOPED__={'en0': en0, 'en7': dict(FTPPassive=1, HTTPEnable=1, HTTPProxy='x', HTTPPort=1)})

        apply = self.api.SCPreferencesApplyChanges

        def publish(prefs):
            done = apply(prefs)
            self.api.live = scoped(self.api.disk)
            return done

        self.api.live = scoped(ORIGINAL)
        with patch.object(self.api, 'SCPreferencesApplyChanges', publish):
            self.run_switch(lambda: self.assertEqual(self.backend.read().fields, TARGET))
        self.assertEqual(self.api.disk, ORIGINAL)
        # Its own entry still has to agree with the common one.
        for own in ({'en0': TARGET}, {'en7': ORIGINAL}):
            self.api.live = dict(ORIGINAL, __SCOPED__=own)
            with patch.object(mac.time, 'sleep'), self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
                self.backend.read()

    def test_effective_proxy_drift_and_split_primary_services_are_refused(self):
        before = self.backend.read()
        self.api.live = TARGET.copy()
        with self.assertRaises(sp.ProxyError):
            self.backend.compare_exchange(before, TARGET)
        self.api.live = ORIGINAL.copy()
        split = {'v4': dict(PrimaryService='service-a', PrimaryInterface='en0'),
                 'v6': dict(PrimaryService='service-b', PrimaryInterface='en1')}
        with patch.object(self.api, 'SCDynamicStoreCopyMultiple', return_value=split):
            with self.assertRaises(sp.ProxyError):
                self.backend.compare_exchange(before, TARGET)
        self.assertFalse(self.api.writes)

    def test_acknowledged_but_invisible_apply_does_not_count_as_success(self):
        with patch.object(self.api, 'SCPreferencesApplyChanges', return_value=True), patch.object(mac.time, 'sleep'):
            with self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
                self.run_switch()
        self.assertEqual(self.api.disk, ORIGINAL)
        self.assertEqual(self.api.live, ORIGINAL)
        self.assertFalse(self.switch.journal.exists())

    def test_commit_and_apply_errors_do_not_report_success(self):
        self.api.commit_ok = False
        with self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
            self.run_switch()
        self.assertEqual(self.api.writes, [])
        self.api.commit_ok = True
        self.api.apply_failures = 1
        with self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
            self.run_switch()
        self.assertEqual(len(self.api.writes), 2)
        self.assertEqual(self.api.disk, ORIGINAL)
        self.assertEqual(self.api.live, ORIGINAL)
        self.assertFalse(self.switch.journal.exists())

    def test_intervening_edit_is_not_overwritten_on_failure(self):
        def foreign_change():
            self.api.disk = self.api.live = dict(ORIGINAL, **sp.MacOS.target(PORT + 1))

        self.api.before_apply = foreign_change
        self.api.apply_failures = 1
        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.run_switch()
        self.assertEqual(len(self.api.writes), 1)
        self.assertEqual(self.api.live['HTTPPort'], PORT + 1)
        self.assertTrue(self.switch.journal.is_file())

    def test_failed_restore_is_recoverable_only_after_explicit_confirmation(self):
        with self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
            self.run_switch(lambda: setattr(self.api, 'apply_failures', 1))
        self.assertTrue(self.switch.journal.is_file())
        self.assertEqual(self.api.disk, ORIGINAL)
        self.assertEqual(mac._manual(self.api.live), TARGET)
        self.assertEqual(self.switch.inspect_recovery().action, 'refresh')
        self.switch.recover(confirmed=True)
        self.assertEqual(len(self.api.writes), 2)
        self.assertEqual(self.api.disk, ORIGINAL)
        self.assertEqual(self.api.live, ORIGINAL)
        self.assertFalse(self.switch.journal.exists())


class NativeChecks(unittest.TestCase):
    """The scripts for a disposable machine must refuse this one."""

    @classmethod
    def setUpClass(cls):
        folder = paths.PACKAGE.parent / 'packaging' / 'native_checks'
        with patch.object(sys, 'path', [str(folder), *sys.path]):
            cls.mac = importlib.import_module('system_proxy_macos')
            cls.windows = importlib.import_module('system_proxy_windows')

    def test_no_part_starts_outside_a_github_hosted_machine(self):
        hosted = {'GITHUB_ACTIONS': 'true', 'RUNNER_ENVIRONMENT': 'self-hosted'}
        for system in (self.mac.MacOS, self.windows.Windows):
            for environ in ({}, {'GITHUB_ACTIONS': 'true'}, hosted):
                with self.subTest(system=system.platform, environ=environ), \
                        patch.dict(os.environ, environ, clear=True), \
                        patch.object(subprocess, 'Popen', side_effect=AssertionError('changed this machine')), \
                        contextlib.redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(self.mac.main(system, []), 2)
                    self.assertEqual(json.loads(output.getvalue())['code'], 'disposable_machine_required')
                    for arguments in (['--owner', '1', '--mode', 'stop'], ['--part', 'put', '{}'],
                                      ['--part', 'authorized', '1']):
                        with self.assertRaisesRegex(RuntimeError, 'disposable_machine_required'):
                            self.mac.main(system, arguments)

    def test_reads_the_answers_of_the_system_tools(self):
        order = ('An asterisk (*) denotes that a network service is disabled.\n(1) Thunderbolt Bridge\n'
                 '(Hardware Port: Thunderbolt Bridge, Device: bridge0)\n\n(2) Дом (2)\n'
                 '(Hardware Port: Ethernet, Device: en0)\n\n(3) VPN\n(Hardware Port: a.b, Device: )\n')
        self.assertEqual(self.mac.service_name('  gateway: 10.0.0.1\n  interface: en0\n', order), 'Дом (2)')
        off = 'Enabled: No\nServer: \nPort: 0\nAuthenticated Proxy Enabled: 0\n'
        self.assertEqual(self.mac.parse_saved(off), (False, '', 0))
        self.assertEqual(self.mac.parse_saved(off.replace('No', 'Yes').replace('Server: ', 'Server: a.b')
                                              .replace('Port: 0', 'Port: 80')), (True, 'a.b', 80))
        self.assertEqual(self.mac.parse_active(
            '<dictionary> {\n  HTTPEnable : 1\n  HTTPPort : 80\n  HTTPProxy : a.b\n  HTTPSEnable : 0\n'
            '  __SCOPED__ : <dictionary> {\n    HTTPSEnable : 1\n  }\n}\n'), {'HTTP': ('a.b', 80)})
        route = self.windows.parse_route
        self.assertEqual(route(3, 'http=127.0.0.1:80;https=127.0.0.1:81'),
                         {'HTTP': ('127.0.0.1', 80), 'HTTPS': ('127.0.0.1', 81)})
        self.assertEqual(route(3, 'a.b:80'), dict.fromkeys(('HTTP', 'HTTPS'), ('a.b', 80)))
        self.assertEqual((route(1, 'a.b:80'), route(3, None)), ({}, {}))

    def test_windows_check_runs_with_detection_on_and_puts_every_state_back(self):
        """Windows enables automatic detection by default, so most sessions start from it."""
        values, connections, calls = {'AutoDetect': (1, 4)}, {'DefaultConnectionSettings': (b'x', 3)}, []
        flags = [9]

        def read(key, name):
            if name not in key:
                raise FileNotFoundError
            return key[name]

        registry = SimpleNamespace(
            HKEY_CURRENT_USER=1, KEY_SET_VALUE=2, REG_DWORD=4, QueryValueEx=read,
            OpenKey=lambda root, path, *access: contextlib.nullcontext(
                connections if path.endswith('Connections') else values),
            SetValueEx=lambda key, name, reserved, kind, data: key.__setitem__(name, (data, kind)),
            DeleteValue=lambda key, name: (read(key, name), key.pop(name)))

        def get_option(handle, option, target, size):
            item = target._obj.items[0]
            self.assertEqual((handle, option, item.code), (None, 75, 10))
            item.value.number = flags[0]
            return True

        def set_option(handle, option, target, size):
            item = target._obj.items[0]
            self.assertEqual((handle, option, size, item.code), (None, 75, target._obj.size, 1))
            flags[0] = item.value.number
            values['ProxyEnable'] = (item.value.number >> 1 & 1, 4)     # WinINet rewrites its older copy.
            return True

        native = SimpleNamespace(get_option=get_option, set_option=set_option, notify=lambda: calls.append('notify'))
        system = self.windows.Windows()

        def child(*part):
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(system.part(*part), 0)
            return output.getvalue()

        system._child = child
        machine = SimpleNamespace(change=lambda label, do, undo, attempts: calls.append((do, undo)))
        with patch.dict(sys.modules, winreg=registry), \
                patch('proxy_workbench.network.system_proxy_windows._Native', return_value=native):
            original = system.saved()
            self.assertEqual(original, dict.fromkeys(('ProxyEnable', 'ProxyServer', 'ProxyOverride', 'AutoDetect'),
                                                     None) | {'detects': True})
            self.assertEqual(system.prepare(machine), dict(connection_found=[9, 1]))
            self.assertEqual((calls, flags), ([], [9]), 'detection stays on')
            seen = []
            for name, state in (*system.variants(original, 80), ('undo', original)):
                seen.append((state['detects'], bool(state['ProxyEnable'] and state['ProxyEnable'][0])))
                command = system.undo(state)[0]
                child(*command[command.index('--part') + 1:])
                self.assertEqual(system.saved(), state, name)
                self.assertEqual(flags[0], 1 | 2 * seen[-1][1] | 8 * seen[-1][0], name)
            self.assertLessEqual({(True, False), (False, False), (True, True)}, set(seen))
            calls.clear()
            connections.clear()
            self.assertEqual(system.prepare(machine), dict(connection_found=[0, None]))
            self.assertEqual((calls[1], flags), ('notify', [9]))
            undo = calls[0][1][0]
            child(*undo[undo.index('--part') + 1:])
            self.assertEqual(flags, [1])

    def test_undo_commands_lead_back_to_the_saved_setting(self):
        system = object.__new__(self.mac.MacOS)
        system.service = 'Wi-Fi'
        for state in ({'HTTP': (False, '', 0), 'HTTPS': (True, 'office.invalid', 8443)},
                      {'HTTP': (False, 'old.invalid', 3128), 'HTTPS': (False, '', 0)}):
            fields = dict(TARGET)
            for command in system.undo(state):
                fields = networksetup(command[1:], fields)
            self.assertEqual({scheme: (bool(fields[scheme + 'Enable']), fields[scheme + 'Proxy'],
                                       fields[scheme + 'Port']) for scheme in state}, state)

    def test_gateway_answers_for_the_test_name_and_relays_the_rest(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        with socket.create_server(('127.0.0.1', 0)) as server, self.mac.Gateway() as gateway:
            def echo():
                peer, _ = server.accept()
                with peer:
                    peer.sendall(peer.recv(16).upper())

            threading.Thread(target=echo, daemon=True).start()
            answers = []
            for request, body in ((f'GET http://{self.mac.SITE}/ HTTP/1.1\r\n\r\n', b''),
                                  (f'CONNECT {self.mac.SITE}:443 HTTP/1.1\r\n\r\n', b''),
                                  (f'CONNECT 127.0.0.1:{server.getsockname()[1]} HTTP/1.1\r\n\r\n', b'ping')):
                with socket.create_connection(('127.0.0.1', gateway.port), 5) as client:
                    client.sendall(request.encode('ascii'))
                    answer = client.recv(4096)
                    if body:
                        client.sendall(body)
                    while part := client.recv(4096):
                        answer += part
                answers.append(answer)
            gateway.shutdown()
        self.assertTrue(answers[0].endswith(self.mac.MARKER.encode('ascii')))
        self.assertIn(b' 502 ', answers[1])
        self.assertTrue(answers[2].endswith(b'\r\n\r\nPING'), answers[2])
        self.assertEqual(gateway.seen[1], ('CONNECT', self.mac.SITE + ':443'))
