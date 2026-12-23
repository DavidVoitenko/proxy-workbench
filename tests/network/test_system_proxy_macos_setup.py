"""networksetup and the password window, replaced by a model. No system settings are read or changed."""
from contextlib import contextmanager
import inspect
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.network import system_proxy as sp, system_proxy_macos as mac
from proxy_workbench.network import system_proxy_networksetup as ns, system_proxy_runtime as runtime
from proxy_workbench.network import system_proxy_watch as watch
from tests.support.offline_guard import offline_network
from tests.network.test_system_proxy import HEALTHY, PORT, Stop
from tests.network.test_system_proxy_macos136 import FakeSC, networksetup


TARGET = sp.MacOS.target(PORT)
OTHER = sp.MacOS.target(PORT + 1)
NEVER_SET = dict(ExceptionsList=['one.invalid'], FTPPassive=1)
BEFORE = {
    'never set': NEVER_SET,
    'on': dict(NEVER_SET, HTTPEnable=1, HTTPProxy='office.invalid', HTTPPort=8080,
               HTTPSEnable=1, HTTPSProxy='office.invalid', HTTPSPort=8443),
    'off with an address': dict(NEVER_SET, HTTPEnable=0, HTTPProxy='old.invalid', HTTPPort=3128, HTTPSEnable=0),
    'half on': dict(NEVER_SET, HTTPEnable=1, HTTPProxy='office.invalid', HTTPPort=8080, HTTPSEnable=0),
    'saved port only': dict(NEVER_SET, HTTPEnable=0, HTTPPort=3128, HTTPSEnable=0),
}


def effective(fields):
    """The dynamic store: a proxy without an address is off, and an address is shown only when on."""
    result = {key: value for key, value in fields.items() if not key.startswith('HTTP')}
    for scheme in ('HTTP', 'HTTPS'):
        on = bool(fields.get(scheme + 'Enable') and fields.get(scheme + 'Proxy') and fields.get(scheme + 'Port'))
        if on:
            result.update({scheme + key: fields[scheme + key] for key in ('Enable', 'Proxy', 'Port')})
        elif scheme + 'Enable' in fields:
            result[scheme + 'Enable'] = 0
    return result


def listing(rows):
    """`networksetup -listnetworkserviceorder` for (name, device) pairs. An asterisk marks a disabled service."""
    text = 'An asterisk (*) denotes that a network service is disabled.\n'
    for number, (name, device) in enumerate(rows, 1):
        mark = '*' if name.startswith('*') else number
        text += f'({mark}) {name.removeprefix("*")}\n(Hardware Port: Some Port, Device: {device})\n\n'
    return text


def owned(fields):
    return ns.canonical(fields)


AUTHORIZATION = mac._authorization  # Before the fixture replaces the window.


class Killed(BaseException):
    """The process is gone: nothing after this runs in it."""


@unittest.skipUnless(os.name == 'posix', 'the lock and the tool exist only on macOS')
class Fixture(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch.object(mac.ct, 'CDLL', side_effect=AssertionError('unexpected native call')))
        self.enterContext(patch.object(mac, '_bindings', side_effect=lambda: self.api))
        for method in ('_cf', '_scalar', '_items'):
            self.enterContext(patch.object(mac._Native, method, lambda self, value: value))
        self.clock = self.enterContext(patch.object(ns.time, 'sleep'))
        self.enterContext(patch.object(mac, '_authorization', self.window))
        for name in ('_observe', '_views'):
            self.enterContext(patch.object(mac, name, self.mortal(getattr(mac, name))))
        self.windows = 0
        self.grant = True
        self.start(NEVER_SET)

    def mortal(self, function):
        def call(*args, **options):
            if self.dead:
                raise Killed
            return function(*args, **options)
        return call

    def start(self, before):
        self.api = FakeSC()
        self.api.privileged = False
        self.api.disk, self.api.live = before.copy(), effective(before)
        self.commands = []
        self.before_run = self.after_run = lambda number: None
        self.lag = self.dead = False
        self.services = [('Thunderbolt Bridge', 'bridge0'), ('Wi-Fi', 'en0'), ('VPN', '')]
        self.lists, self.name = 0, 'Wi-Fi'
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.operations, self.switch = self.launch()

    def launch(self):
        """A fresh process with the same private directory."""
        self.dead = False
        operations = mac.Operations(self.folder)
        operations.writer._run = self.run_tool
        operations.writer._start = self.list_services
        return operations, sp.Switch(self.folder, sp.MacOS, operations)

    def list_services(self, command, *, stdout):
        self.assertEqual((command, stdout), (['-listnetworkserviceorder'], subprocess.PIPE))
        self.lists += 1
        return SimpleNamespace(returncode=0, stdout=listing(self.services).encode('utf-8'))

    def run_tool(self, command, guard):
        self.before_run(len(self.commands))
        self.assertFalse(self.api.locked)
        self.assertEqual(command[1], self.name)
        self.commands.append(command)
        self.api.disk = networksetup(command, self.api.disk)
        if not self.lag:
            self.api.live = effective(self.api.disk)
        self.after_run(len(self.commands))

    @contextmanager
    def window(self):
        self.windows += 1
        self.assertFalse(self.api.locked)
        if not self.grant:
            raise sp.ProxyError('authorization_denied')
        yield 'granted'

    def refuse(self, number=0):
        raise ns.Refused('write_failed')

    def run_switch(self, during=lambda: None):
        self.switch.run(PORT, confirmed=True, stop=Stop(during), probe=lambda _: HEALTHY)

    def mark(self):
        return (self.folder / ns.LOCK).read_bytes()

    def assertRestored(self, before):
        self.assertEqual(owned(self.api.disk), owned(before))
        self.assertEqual(self.api.live, effective(self.api.disk))
        self.assertEqual(self.api.disk['ExceptionsList'], ['one.invalid'])
        self.assertFalse(self.switch.journal.exists())


class Commands(Fixture):
    def test_every_previous_setting_returns_without_a_lock_or_a_window(self):
        for name, before in BEFORE.items():
            with self.subTest(before=name):
                self.start(before)

                def during():
                    self.assertEqual({k: v for k, v in self.api.disk.items() if k in TARGET}, TARGET)
                    self.assertEqual(self.api.live['HTTPSPort'], PORT)
                    self.assertEqual(self.mark(), b'')
                    self.assertEqual(self.commands, [['-setwebproxy', 'Wi-Fi', '127.0.0.1', str(PORT)],
                                                     ['-setsecurewebproxy', 'Wi-Fi', '127.0.0.1', str(PORT)]])
                    self.commands.clear()

                self.run_switch(during)
                self.assertRestored(before)
                self.assertEqual(self.mark(), b'')
                self.assertEqual(self.api.writes, [])
        self.assertEqual(self.windows, 0)
        if os.name == 'posix':
            self.assertEqual((self.folder / ns.LOCK).stat().st_mode & 0o777, 0o600)

    def test_exact_commands_put_back_an_address_that_was_off(self):
        self.start(BEFORE['off with an address'])
        self.run_switch(self.commands.clear)
        self.assertEqual(self.commands, [
            ['-setwebproxy', 'Wi-Fi', 'old.invalid', '3128'], ['-setwebproxystate', 'Wi-Fi', 'off'],
            ['-setsecurewebproxy', 'Wi-Fi', 'Empty', '0'], ['-setsecurewebproxystate', 'Wi-Fi', 'off']])

    def test_an_address_the_tool_would_erase_is_refused_before_any_write(self):
        self.start(dict(HTTPEnable=0, HTTPProxy='Empty', HTTPPort=80))
        with self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
            self.run_switch()
        self.assertEqual(self.commands, [])
        self.assertFalse(self.switch.journal.exists())

    def test_the_tool_gets_its_own_name_of_the_service_not_the_translated_one(self):
        """On a German Mac this process sees "WLAN". networksetup answers that there is no such service."""
        self.api.names['service-a'] = 'WLAN'
        self.api.extra_service['UserDefinedName'] = 'Wi-Fi'
        self.run_switch()
        self.assertEqual({command[1] for command in self.commands}, {'Wi-Fi'})
        self.assertRestored(NEVER_SET)
        self.assertEqual(self.lists, 1)  # Not on every check of the route.
        self.api.names['service-z'] = 'Renamed'
        self.operations.read()
        self.operations.read()
        self.assertEqual(self.lists, 2)

    def test_two_services_on_one_device_are_told_apart_by_the_name(self):
        self.services.insert(0, ('Wi-Fi 2', 'en0'))
        self.run_switch()
        self.assertRestored(NEVER_SET)
        self.start(NEVER_SET)
        self.services = [('*Old Wi-Fi', 'en0'), ('Wi-Fi', 'en0')]
        self.run_switch()
        self.assertRestored(NEVER_SET)

    def test_ambiguous_service_name_is_refused(self):
        for services in ([('Wi-Fi', 'en0'), ('WI-FI', 'en1')], [('Work', 'en0'), ('Home', 'en0')],
                         [('Wi-Fi', 'en1')], [('*Wi-Fi', 'en0')], []):
            with self.subTest(services=services):
                self.start(NEVER_SET)
                self.services = services
                with self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
                    self.run_switch()
                self.assertEqual(self.commands, [])
                self.assertFalse(self.switch.journal.exists())
        self.start(NEVER_SET)
        self.api.names['service-z'] = 'WI-FI'  # Hidden from the list, but not from the tool.
        with self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
            self.run_switch()
        self.assertEqual(self.commands, [])


class Interruptions(Fixture):
    def crash(self, before, number, *, after):
        """Kill the process around one command. Nothing that it would clean up still works."""
        self.start(before)

        def kill(count):
            if self.dead or count == number:
                self.dead = True
                raise Killed

        setattr(self, 'after_run' if after else 'before_run', kill)
        with self.assertRaises(Killed):
            self.run_switch()
        self.before_run = self.after_run = lambda count: None
        self.operations, self.switch = self.launch()

    def test_recovery_after_a_kill_around_every_command(self):
        for name, before in BEFORE.items():
            self.start(before)
            self.run_switch()
            total = len(self.commands)
            self.assertGreater(total, 3)
            for number in range(total):
                for after in (False, True):
                    with self.subTest(before=name, command=number, after=after):
                        self.crash(before, number + after, after=after)
                        untouched = owned(self.api.disk) == owned(before)
                        self.assertTrue(self.switch.journal.is_file())
                        done = len(self.commands)
                        plan = self.switch.inspect_recovery()
                        self.assertEqual(len(self.commands), done)
                        self.assertEqual(plan.action, 'retire' if untouched else 'restore')
                        self.switch.recover(confirmed=True, reviewed=plan)
                        self.assertRestored(before)

    def test_half_a_pair_without_the_mark_is_the_users_own_setting(self):
        self.crash(NEVER_SET, 1, after=True)
        self.assertEqual(self.api.disk['HTTPPort'], PORT)
        self.assertNotIn('HTTPSPort', self.api.disk)
        (self.folder / ns.LOCK).write_bytes(b'')
        disk = self.api.disk.copy()
        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.switch.recover(confirmed=True)
        self.assertEqual(self.api.disk, disk)
        self.assertEqual(len(self.commands), 1)
        self.assertTrue(self.switch.journal.is_file())

    def test_an_edit_after_the_kill_is_kept_even_with_the_mark(self):
        self.crash(NEVER_SET, 1, after=True)
        self.api.disk.update(HTTPSEnable=1, HTTPSProxy='mine.invalid', HTTPSPort=1)
        self.api.live = effective(self.api.disk)
        with self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
            self.switch.recover(confirmed=True)
        self.assertEqual(self.api.disk['HTTPSProxy'], 'mine.invalid')
        self.assertEqual(len(self.commands), 1)
        self.assertTrue(self.switch.journal.is_file())

    def test_only_a_restoration_continues_an_interrupted_exchange(self):
        before = self.operations.read()
        self.crash(NEVER_SET, 1, after=True)
        self.assertFalse(self.operations.compare_exchange(before, TARGET))
        self.assertEqual(len(self.commands), 1)
        self.assertTrue(self.operations.restore_exchange(sp.Snapshot(
            before.scope, TARGET, False, False, False, False), before.fields))
        self.assertEqual(self.operations.read(), before)

    def test_saved_but_unused_settings_are_applied_with_one_more_run(self):
        for name in ('on', 'never set', 'off with an address'):
            with self.subTest(before=name):
                before = BEFORE[name]
                self.start(before)
                with self.switch._guard():
                    self.switch._save(self.switch._record(self.operations.read(), PORT))
                self.api.live = effective(dict(before, **TARGET))
                self.assertEqual(self.switch.inspect_recovery().action, 'refresh')
                self.switch.recover(confirmed=True)
                self.assertEqual(len(self.commands), 1)
                self.assertRestored(before)


class LostNetwork(Fixture):
    """Sleep, a plane or a restarted router: for a while no service is the primary one."""

    def disconnect(self):
        self.api.connected, self.api.live = False, {}

    def connect(self):
        self.api.connected, self.api.live = True, effective(self.api.disk)

    def test_a_session_outlives_a_lost_network(self):
        def during():
            self.disconnect()
            self.assertEqual(self.operations.read().fields, TARGET)
            self.connect()

        self.run_switch(during)
        self.assertRestored(NEVER_SET)

    def test_stopping_without_a_network_puts_every_setting_back(self):
        for name, before in BEFORE.items():
            with self.subTest(before=name):
                self.start(before)
                run = self.operations.writer._run

                def offline(command, guard):
                    run(command, guard)
                    self.api.live = {}

                def during():
                    self.operations.writer._run = offline
                    self.disconnect()

                self.run_switch(during)
                self.connect()
                self.assertRestored(before)
                self.assertEqual(self.mark(), b'')

    def test_an_edit_without_a_network_is_still_a_conflict(self):
        def during():
            self.disconnect()
            self.api.disk = dict(self.api.disk, **OTHER)

        with self.assertRaisesRegex(sp.ProxyError, 'read_failed|settings_changed'):
            self.run_switch(during)
        self.assertEqual(len(self.commands), 2)
        self.assertEqual(owned(self.api.disk), OTHER)
        self.assertTrue(self.switch.journal.is_file())

    def test_another_service_after_the_network_returns_ends_the_session_without_a_write(self):
        def during():
            self.disconnect()
            self.operations.read()
            self.connect()
            self.api.scope = 'service-z'
            self.assertEqual(self.operations.read().scope, 'service-z')

        self.services[0] = 'Thunderbolt Bridge', 'en0'
        self.services[1] = 'Wi-Fi', 'en1'
        self.api.names = {'service-a': 'Thunderbolt Bridge', 'service-z': 'Wi-Fi'}
        self.name = 'Thunderbolt Bridge'
        with self.assertRaisesRegex(sp.ProxyError, 'scope_changed'):
            self.run_switch(during)
        self.assertEqual(len(self.commands), 2)
        self.assertTrue(self.switch.journal.is_file())

    def test_no_new_route_is_set_without_a_network(self):
        before = self.operations.read()
        self.disconnect()
        with self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
            self.operations.compare_exchange(before, TARGET)
        with self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
            self.run_switch()
        self.assertFalse(self.switch.journal.exists())
        self.operations, self.switch = self.launch()
        with self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
            self.run_switch()
        self.assertEqual((self.commands, self.api.disk), ([], NEVER_SET))

    def test_no_password_window_without_a_network(self):
        def during():
            self.disconnect()
            self.windows = 0

        self.before_run = self.refuse
        with self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
            self.run_switch(during)
        self.assertEqual(self.windows, 0)
        self.connect()
        self.switch.recover(confirmed=True)
        self.assertEqual(self.windows, 1)
        self.assertEqual(owned(self.api.disk), owned(NEVER_SET))
        self.assertFalse(self.switch.journal.exists())


class OtherWriters(Fixture):
    def edit(self, **fields):
        self.api.disk = dict(self.api.disk, **fields)
        self.api.live = effective(self.api.disk)

    def test_edit_between_the_two_commands_stops_and_survives(self):
        self.after_run = lambda count: count == 1 and self.edit(**{k: v for k, v in OTHER.items() if 'HTTPS' in k})
        with self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
            self.run_switch()
        self.assertEqual(len(self.commands), 1)
        self.assertEqual(self.api.disk['HTTPSPort'], PORT + 1)
        self.assertTrue(self.switch.journal.is_file())

    def test_edit_during_the_session_survives_and_ends_it(self):
        with self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.run_switch(lambda: self.edit(**OTHER))
        self.assertEqual(len(self.commands), 2)
        self.assertEqual(owned(self.api.disk), OTHER)
        self.assertTrue(self.switch.journal.is_file())

    def test_a_change_before_the_first_command_prevents_every_write(self):
        before = self.operations.read()
        self.edit(**OTHER)
        self.assertFalse(self.operations.compare_exchange(before, TARGET))
        self.start(NEVER_SET)
        before = self.operations.read()
        self.api.scope = 'service-z'
        self.assertFalse(self.operations.compare_exchange(before, TARGET))
        self.start(NEVER_SET)
        before = self.operations.read()
        write = ns._Guard.write

        def late(guard, mark):
            write(guard, mark)
            self.edit(**OTHER)

        with patch.object(ns._Guard, 'write', late):
            self.assertIs(self.operations.compare_exchange(before, TARGET), False)
        self.assertEqual(self.commands, [])
        self.assertEqual(owned(self.api.disk), OTHER)
        self.assertEqual(self.mark(), b'')

    def test_an_edit_before_the_first_command_leaves_nothing_to_recover(self):
        write = ns._Guard.write

        def late(guard, mark):
            write(guard, mark)
            self.edit(**OTHER)

        with patch.object(ns._Guard, 'write', late), self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.run_switch()
        self.assertEqual(self.commands, [])
        self.assertEqual(owned(self.api.disk), OTHER)
        self.assertFalse(self.switch.journal.exists())

    def test_a_route_that_another_program_publishes_is_a_conflict(self):
        self.after_run = lambda count: count == 1 and setattr(self.api, 'live', dict(OTHER))
        with self.assertRaisesRegex(sp.ProxyError, 'read_failed'):
            self.run_switch()
        self.assertEqual(len(self.commands), 1)
        self.assertEqual(self.api.live, OTHER)

    def test_waits_for_a_late_route_and_reports_one_that_never_comes(self):
        self.lag = True
        self.clock.side_effect = lambda _: setattr(self.api, 'live', effective(self.api.disk))
        before = self.operations.read()
        self.assertIs(self.operations.compare_exchange(before, TARGET), True)
        self.assertEqual(self.mark(), b'')
        self.clock.side_effect = None
        with self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
            self.operations.restore_exchange(self.operations.read(), before.fields)
        self.assertNotEqual(self.mark(), b'')
        self.assertEqual(self.operations.read_for_restore(before.fields, PORT), (before, True))


class PasswordWindow(Fixture):
    def test_one_atomic_commit_after_the_system_window(self):
        for name, before in BEFORE.items():
            with self.subTest(before=name):
                self.start(before)
                self.windows = 0
                self.before_run = self.refuse

                def during():
                    self.assertEqual(self.windows, 1)
                    self.assertEqual(len(self.api.writes), 1)
                    self.assertEqual({k: v for k, v in self.api.writes[0].items() if k in TARGET}, TARGET)
                    self.assertEqual(self.mark(), b'')

                self.run_switch(during)
                self.assertEqual((self.windows, len(self.api.writes), self.commands), (2, 2, []))
                self.assertEqual(owned(self.api.disk), owned(before))
                self.assertEqual(self.api.disk['ExceptionsList'], ['one.invalid'])
                self.assertFalse(self.switch.journal.exists())
                self.assertFalse(self.api.locked)

    def test_closing_the_window_changes_nothing_and_is_reported(self):
        self.before_run, self.grant = self.refuse, False
        choice = SimpleNamespace(port=PORT, personal=True, probe=lambda _: HEALTHY)
        manager = runtime.Manager(None, self.folder / 'session', sp.MacOS, self.operations)
        manager.supported = manager.enabled = True
        manager._watch = None
        self.addCleanup(manager.close)
        with patch.object(runtime, 'select', return_value=choice):
            offer = manager.action(dict(action='prepare', allow_public=False))
        manager.action(dict(action='start', confirm=True, allow_public=False, review=offer['review']))
        thread = manager._thread
        if thread:
            thread.join(5)
        status = manager.status()
        self.assertEqual((status['state'], status['code']), ('error', 'authorization_denied'))
        self.assertEqual((self.windows, self.api.writes, self.api.disk), (1, [], NEVER_SET))
        self.assertFalse(manager.switch.journal.exists())

    def test_settings_changed_while_the_window_was_open_are_not_overwritten(self):
        self.before_run = self.refuse
        window = self.window

        @contextmanager
        def slow():
            with window() as granted:
                self.api.disk = dict(NEVER_SET, **OTHER)
                self.api.live = effective(self.api.disk)
                yield granted

        with patch.object(mac, '_authorization', slow), self.assertRaisesRegex(sp.ProxyError, 'settings_changed'):
            self.run_switch()
        self.assertEqual(self.api.writes, [])
        self.assertEqual(owned(self.api.disk), OTHER)
        self.assertFalse(self.operations.denied)
        # Nothing was written, so nothing asks for a recovery that could never succeed.
        self.assertFalse(self.switch.journal.exists())
        self.assertEqual(self.mark(), b'')

    def test_refusal_after_the_first_command_restores_the_half_through_the_window(self):
        self.before_run = lambda number: number and self.refuse()
        with self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
            self.run_switch()
        self.assertEqual((len(self.commands), self.windows, len(self.api.writes)), (1, 1, 1))
        self.assertRestored(NEVER_SET)

    def test_closing_the_window_keeps_a_half_written_pair_recoverable(self):
        self.before_run, self.grant = lambda number: number and self.refuse(), False
        with self.assertRaisesRegex(sp.ProxyError, 'write_failed'):
            self.run_switch()
        self.assertEqual((len(self.commands), self.windows, self.api.writes), (1, 1, []))
        self.assertTrue(self.operations.denied)
        self.assertEqual(self.api.disk['HTTPPort'], PORT)
        self.assertTrue(self.switch.journal.is_file())
        self.operations, self.switch = self.launch()
        self.grant = True
        self.assertEqual(self.switch.inspect_recovery().action, 'restore')
        self.switch.recover(confirmed=True)
        self.assertEqual((len(self.commands), self.windows), (1, 2))
        self.assertRestored(NEVER_SET)

    def test_window_asks_for_the_network_right_and_always_gives_it_back(self):
        calls = []

        def copy(ref, rights, environment, flags, granted):
            item = rights._obj.items[0]
            calls.append((rights._obj.count, item.name, item.length, item.flags, flags))
            return self.status

        api = SimpleNamespace(AuthorizationCreate=lambda *args: 0, AuthorizationCopyRights=copy,
                              AuthorizationFree=lambda ref, flags: calls.append(flags))
        for self.status in (0, -60006, -60007):
            calls.clear()
            with self.subTest(status=self.status), patch.object(mac, '_security', return_value=api):
                session = AUTHORIZATION()
                if self.status:
                    with self.assertRaisesRegex(sp.ProxyError, 'authorization_denied'):
                        session.__enter__()
                else:
                    with session:
                        self.assertEqual(len(calls), 1)
                self.assertEqual(calls, [(1, b'system.services.systemconfiguration.network', 0, 0, 0x13), 8])


def _tool(folder, body):
    path = Path(folder) / 'tool'
    path.write_text(f'#!{sys.executable} -S\n' + textwrap.dedent(body), encoding='utf-8')
    path.chmod(0o700)
    return str(path)


@unittest.skipUnless(os.name == 'posix', 'the lock and the tool exist only on macOS')
class Processes(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def run_tool(self, body, command=('-setwebproxystate', 'Wi-Fi', 'off')):
        writer = ns.NetworkSetup(self.folder, _tool(self.folder, body))
        with writer.exclusive() as guard:
            writer._run(list(command), guard)

    def test_arguments_reach_the_tool_unchanged_and_without_our_environment(self):
        command = ['-setwebproxy', 'Дом "$(id)" *', '127.0.0.1', '1']
        with patch.dict(os.environ, SECRET_FIXTURE='private'):
            self.run_tool(f'''
                import json, os, sys
                rows = [sys.argv[1:], sorted(k for k in os.environ if 'SECRET' in k), sys.stdin.read()]
                open({str(self.folder / 'seen')!r}, 'w', encoding='utf-8').write(json.dumps(rows))
            ''', command)
        self.assertEqual(json.loads((self.folder / 'seen').read_text(encoding='utf-8')), [command, [], ''])

    def test_the_name_comes_from_the_tools_own_list(self):
        rows = listing([('Мост "Thunderbolt" (2)', 'bridge0'), ('*Дом', 'en0'), ('Дом (Wi-Fi)', 'en0'), ('VPN', '')])
        log = self.folder / 'log'
        tool = _tool(self.folder, f'''
            import sys
            open({str(log)!r}, 'a').write(' '.join(sys.argv[1:]) + chr(10))
            sys.stdout.buffer.write({rows.encode('utf-8')!r})
            raise SystemExit(len(open({str(log)!r}).readlines()) == 3)
        ''')
        writer = ns.NetworkSetup(self.folder / 'private', tool)
        own, every = ('WLAN', 'Wi-Fi'), ('Bridge', 'WLAN')
        for _ in range(3):
            self.assertEqual(writer.service(own, every, 'en0'), 'Дом (Wi-Fi)')
        self.assertEqual(writer.service(own, every, 'bridge0'), 'Мост "Thunderbolt" (2)')
        self.assertEqual(log.read_text().split(), ['-listnetworkserviceorder'] * 2)
        with self.assertRaisesRegex(sp.ProxyError, 'ambiguous_service'):  # Status 1.
            writer.service(own, every, 'en0')
        self.assertEqual(ns.NetworkSetup(self.folder, str(self.folder / 'absent')).service(own, every, 'en0'), 'WLAN')
        self.assertFalse((self.folder / 'private').exists())

    def test_status_14_and_a_missing_tool_mean_that_nothing_was_written(self):
        for status, refused in ((14, True), (7, False), (1, False)):
            with self.subTest(status=status), self.assertRaises(sp.ProxyError) as caught:
                self.run_tool(f'raise SystemExit({status})')
            self.assertIs(type(caught.exception) is ns.Refused, refused)
        writer = ns.NetworkSetup(self.folder, str(self.folder / 'absent'))
        with writer.exclusive() as guard, self.assertRaises(ns.Refused):
            writer._run([], guard)

    def test_a_stuck_tool_is_ended_and_leaves_no_lock(self):
        with patch.object(ns, '_RUN_SECONDS', 0.2), self.assertRaises(sp.ProxyError) as caught:
            self.run_tool('import time; time.sleep(30)')
        self.assertIsNot(type(caught.exception), ns.Refused)
        with ns.NetworkSetup(self.folder).exclusive():
            pass

    def test_a_command_that_outlived_its_owner_blocks_recovery_until_it_ends(self):
        started, finish = self.folder / 'started', self.folder / 'finish'
        tool = _tool(self.folder, f'''
            import os, time
            open({str(started)!r}, 'w').close()
            for _ in range(3000):
                if os.path.exists({str(finish)!r}):
                    break
                time.sleep(0.02)
        ''')
        owner = subprocess.Popen(
            [sys.executable, '-B', '-c', textwrap.dedent('''
                import sys
                from proxy_workbench.network.system_proxy_networksetup import NetworkSetup
                writer = NetworkSetup(*sys.argv[1:])
                with writer.exclusive() as guard:
                    writer._run([], guard)
            '''), str(self.folder), tool], cwd=watch.paths.PACKAGE.parent)
        self.addCleanup(finish.touch)
        self.addCleanup(owner.kill)
        self.wait(started.exists)
        owner.send_signal(signal.SIGKILL)
        owner.wait(5)
        writer = ns.NetworkSetup(self.folder)
        with patch.object(ns, '_LOCK_SECONDS', 0.1), self.assertRaisesRegex(sp.ProxyError, 'session_busy'):
            with writer.exclusive():
                pass
        # Recovery may ask again. This is not a conflict with the user.
        with patch.object(ns, '_LOCK_SECONDS', 0.1), self.assertRaises(sp.ProxyError) as caught:
            mac.Operations(self.folder).read_for_restore({}, PORT)
        self.assertIs(type(caught.exception), sp.ProxyError)
        threading.Timer(0.1, finish.touch).start()
        with writer.exclusive():
            self.assertTrue(finish.exists())

    def wait(self, ready, seconds=60):  # Only a very busy computer needs this long.
        deadline = time.monotonic() + seconds
        while not ready():
            self.assertLess(time.monotonic(), deadline, 'timed out')
            time.sleep(0.02)

    def test_watcher_restores_a_half_written_pair_after_the_desktop_dies(self):
        root, before = self.folder, BEFORE['off with an address']
        (root / 'settings').write_text(json.dumps(before), encoding='utf-8')
        _tool(root, 'import json, os, sys\n' + inspect.getsource(networksetup) + textwrap.dedent(f'''
            if sys.argv[1] == '-listnetworkserviceorder':
                print({listing([('Wi-Fi', 'en0')])!r})
                raise SystemExit
            path = {str(root / 'settings')!r}
            fields = networksetup(sys.argv[1:], json.load(open(path)))
            json.dump(fields, open(path + '.new', 'w'))
            os.replace(path + '.new', path)
            open(path + '.log', 'a').write(sys.argv[1] + chr(10))
        '''))
        owner = subprocess.run(_command('owner', root), cwd=watch.paths.PACKAGE.parent, timeout=60,
                               capture_output=True, env=dict(os.environ, HOME=str(root)))
        self.assertEqual(owner.returncode, 47, owner.stderr)
        self.wait((root / 'watched').exists)
        self.assertEqual((root / 'watched').read_text(), '0')
        self.assertFalse((root / 'journal' / 'system-proxy-recovery.json').exists())
        fields = json.loads((root / 'settings').read_text(encoding='utf-8'))
        self.assertEqual(owned(fields), owned(before))
        self.assertEqual(fields['ExceptionsList'], ['one.invalid'])
        # The only command of the desktop, then the watcher finishes HTTP and never touches HTTPS.
        self.assertEqual((root / 'settings.log').read_text().split(),
                         ['-setwebproxy', '-setwebproxy', '-setwebproxystate'])
        self.assertEqual((root / 'journal' / ns.LOCK).read_bytes(), b'')


class FileSC(FakeSC):
    """The same saved settings in every process. The dynamic store follows at once."""

    def __init__(self, path):
        self.path = path
        super().__init__()
        self.privileged = False

    disk = property(lambda self: json.loads(self.path.read_text(encoding='utf-8')), lambda self, value: None)
    live = property(lambda self: effective(self.disk), lambda self, value: None)


def _command(role, root):
    return [sys.executable, '-B', '-c', 'from tests.network.test_system_proxy_macos_setup import _child; _child()',
            role, str(root)]


def _child():
    from proxy_workbench.__main__ import main

    role, root = sys.argv[1], Path(sys.argv[2])
    api = FileSC(root / 'settings')
    mac._bindings = lambda: api
    for method in ('_cf', '_scalar', '_items'):
        setattr(mac._Native, method, lambda self, value: value)
    runtime.default_dir = lambda: root / 'journal'
    runtime.select = lambda *a, **kw: SimpleNamespace(port=PORT, personal=True, probe=lambda p: HEALTHY)
    operations = mac.Operations(runtime.default_dir())
    operations.writer.tool = str(root / 'tool')
    runtime.native = lambda: (sp.MacOS, operations)
    if os.geteuid() == 0:
        os.geteuid = lambda: 1000
    watch.sys = SimpleNamespace(platform='darwin', executable=sys.executable)
    with offline_network():
        if role == 'watch':
            code = main(['--system-proxy-watch'])
            (root / 'watched.new').write_text(str(code))
            (root / 'watched.new').rename(root / 'watched')
            raise SystemExit(code)
        popen, run = subprocess.Popen, operations.writer._run

        def spawn(command, **options):
            if command == [sys.executable, '-m', 'proxy_workbench.system_proxy_watch']:
                command = _command('watch', root)
            return popen(command, **options)

        def once(command, guard):
            run(command, guard)
            os._exit(47)

        subprocess.Popen = spawn
        operations.writer._run = once
        manager = runtime.Manager(None, runtime.default_dir(), sp.MacOS, operations)
        offer = manager.action(dict(action='prepare', allow_public=False))
        manager.action(dict(action='start', review=offer['review'], allow_public=False, confirm=True))
        manager._thread.join(50)
        raise AssertionError(manager.status())


class Selection(unittest.TestCase):
    def test_desktop_uses_networksetup_with_its_private_directory(self):
        with patch.object(runtime.sys, 'platform', 'darwin'), \
                patch.object(mac, '_bindings', side_effect=AssertionError('no I/O')), \
                patch.object(subprocess, 'run', side_effect=AssertionError('no process')), \
                tempfile.TemporaryDirectory() as folder, \
                patch.object(runtime, 'default_dir', return_value=Path(folder) / 'private'):
            adapter, operations = runtime.native()
            self.assertIs(adapter, sp.MacOS)
            self.assertEqual(operations.writer.tool, '/usr/sbin/networksetup')
            self.assertEqual(operations.writer.directory, Path(folder) / 'private')
            self.assertFalse(operations.writer.directory.exists())


if __name__ == '__main__':
    unittest.main()
