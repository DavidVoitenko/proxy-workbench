"""Automatic proxy detection of Windows around a session, with a model of WinINet instead of the real one."""
from contextlib import nullcontext
import ctypes as c
import importlib
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.base import paths
from proxy_workbench.network import system_proxy as sp, system_proxy_runtime as runtime
from proxy_workbench.network import system_proxy_watch as watch, system_proxy_windows as win
from tests.network import test_sysrestore199 as native
from tests.network.test_system_proxy_windows136 import GATEWAY, PORT, TARGET, SyntheticDLLs, encode


BUILDS = ('separate', 'mirror', 'reader')
WRITES = {'start': 6, 'stop': 4}        # commit, 39, 37, flags, 39, 37 and flags, commit, 39, 37
MANUAL = ({}, {'ProxyEnable': 0}, {'ProxyEnable': 0, 'ProxyServer': ''},
          {'ProxyEnable': 0, 'ProxyServer': 'old.invalid:80'}, {'ProxyEnable': 1, 'ProxyServer': 'office.invalid:3128'})


class Killed(BaseException):
    """The process disappears: nothing after this point runs."""


class WinINet(SyntheticDLLs):
    """The detection flag lives apart from the registry. How its registry entry follows is not documented.

    separate: nobody but us touches the entry. reader: a notification applies an existing
    entry. mirror: additionally, setting the flags writes the entry.
    """

    def __init__(self, build='separate', entry=None, manual=(), auto=8):
        super().__init__()
        self.build, self.auto, self.suspended, self.refuse = build, auto, False, ()
        self.values.update({name: encode(value) for name, value in dict(manual).items()})
        if entry is not None:
            self.values['AutoDetect'] = encode(entry)
        self.step, self.die = 0, None

    def point(self):
        """One write that other programs can see. `die` is the number of the last one."""
        self.step += 1
        if self.step == self.die:
            raise Killed

    def commit(self, handle):
        result = super().commit(handle)
        self.point()
        return result

    def get_option(self, handle, option, pointer, size):
        result = super().get_option(handle, option, pointer, size)
        if self.suspended:
            pointer._obj.items[1].value.number &= ~8
        return result

    def set_option(self, handle, option, data, size):
        if option != 75:
            result = super().set_option(handle, option, data, size)
            if option == 39 and self.build != 'separate' and 'AutoDetect' in self.values:
                self.auto = self.auto & 4 | 8 * win._decode('AutoDetect', self.values['AutoDetect'])
            self.point()
            return result
        options = data._obj
        assert handle is None and options.connection is None and size == options.size == c.sizeof(win._Options)
        assert not self.handles and self.pending is None
        assert [options.items[i].code for i in range(options.count)] == [1, 2][:options.count]
        flags = options.items[0].value.number
        assert flags & 1 and not flags & ~11
        on = flags & 8
        self.events.append(('flags', flags))
        if ('on' if on else 'off') in self.refuse:
            return 0
        self.auto, self.suspended = on, False
        # WinINet rewrites the values that it keeps for older programs.
        self.values['ProxyEnable'] = encode(1 if flags & 2 else 0)
        if options.count == 2:
            self.values['ProxyServer'] = encode(c.wstring_at(options.items[1].value.text))
        elif 'ProxyServer' in self.values:
            self.values['ProxyServer'] = encode('older-copy.invalid:1')
        if self.build == 'mirror':
            self.values['AutoDetect'] = encode(1 if on else 0)
        self.point()
        return 1

    def SetValueEx(self, key, name, reserved, kind, value):
        if name != 'AutoDetect':
            return super().SetValueEx(key, name, reserved, kind, value)
        assert self.handles[key] == (win._SETTINGS, 0x103) and (kind, reserved) == (4, 0)
        self.pending[name] = encode(value)

    def DeleteValue(self, key, name):
        if name != 'AutoDetect':
            return super().DeleteValue(key, name)
        del self.pending[name]

    def seen(self):
        return dict(self.values), self.auto


class Detection(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(win, 'time', SimpleNamespace(sleep=lambda _: None)))

    def use(self, dll):
        self.enterContext(patch.object(win, '_Native', return_value=dll))
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'system-proxy'
        return sp.Switch(folder, sp.Windows, win.Operations())

    def run_session(self, switch, during=lambda: None, **options):
        stop = threading.Event()
        stop.wait = lambda seconds: during() or True
        switch.run(PORT, confirmed=True, stop=stop, probe=lambda port: GATEWAY, **options)

    def cases(self):
        for build in BUILDS:
            for entry in (None, 1) if build != 'separate' else (None, 0, 1):
                for manual in MANUAL:
                    yield build, entry, manual

    def test_detection_is_off_during_a_session_and_comes_back_exactly(self):
        for build, entry, manual in self.cases():
            with self.subTest(build=build, entry=entry, manual=manual):
                dll = WinINet(build, entry, manual)
                switch, before = self.use(dll), dll.seen()

                def during():
                    self.assertEqual(dll.auto, 0)
                    self.assertEqual(dll.values['ProxyServer'], encode(TARGET['ProxyServer']))
                    self.assertNotEqual(dll.values.get('AutoDetect'), encode(1))
                    # Whatever is notified later, detection does not return by itself.
                    dll.set_option(None, 39, None, 0)
                    self.assertEqual(dll.auto, 0)
                    self.assertEqual(switch.operations.read().fields, TARGET)

                self.run_session(switch, during)
                self.assertEqual(dll.seen(), before)
                self.assertFalse(switch.journal.exists())

    def test_an_entry_that_windows_adds_by_itself_does_not_keep_the_session_unfinished(self):
        dll = WinINet('mirror', None, MANUAL[1])
        switch, notify = self.use(dll), dll.set_option

        def insist(handle, option, data, size):
            if option == 39 and 'AutoDetect' not in dll.values:
                dll.values['AutoDetect'] = encode(dll.auto // 8)
            return notify(handle, option, data, size)

        dll.set_option = insist
        self.run_session(switch)
        self.assertEqual((dll.auto, dll.values['AutoDetect'], dll.values['ProxyEnable']), (8, encode(1), encode(0)))
        self.assertFalse(switch.journal.exists())

    def test_nothing_new_is_called_when_detection_is_off(self):
        dll = WinINet(auto=0, manual=MANUAL[-1])
        self.run_session(self.use(dll))
        self.assertEqual(dll.events, ['commit', 39, 37] * 2)

    def test_detection_that_wininet_suspended_on_this_network_is_still_the_owners_choice(self):
        dll = WinINet(manual=MANUAL[1])
        dll.suspended = True
        switch = self.use(dll)
        self.assertEqual(switch.operations.read().fields, {'ProxyEnable': 0, 'AutoDetect': None})
        self.run_session(switch)
        self.assertEqual(dll.auto, 8)

    def interrupt(self, dll, switch, step, call):
        """Run the call in a process that dies right after its write number `step`. False if there were fewer."""
        dll.step, dll.die = 0, step
        try:
            call()
        except Killed:
            return True
        finally:
            dll.die = None
        return False

    def test_a_crash_after_any_write_is_undone_by_the_watcher_or_the_next_start(self):
        for build, entry, manual in self.cases():
            for phase in ('start', 'stop'):
                for step in range(1, 9):
                    with self.subTest(build=build, entry=entry, manual=manual, phase=phase, step=step):
                        dll = WinINet(build, entry, manual)
                        switch, before = self.use(dll), dll.seen()
                        snapshot = switch.operations.read()
                        record = switch._record(snapshot, PORT, watch='a' * 64)
                        with switch._guard():
                            switch._save(record)
                        start = lambda: switch.operations.compare_exchange(snapshot, TARGET)
                        if phase == 'start':
                            died = self.interrupt(dll, switch, step, start)
                        else:
                            self.assertTrue(start())
                            died = self.interrupt(dll, switch, step, lambda: switch.recover(confirmed=True))
                        if not died:
                            self.assertEqual(step, WRITES[phase] + 1)
                            break
                        self.assertTrue(switch.journal.exists())
                        again = sp.Switch(switch.directory, sp.Windows, win.Operations())
                        if step % 2:
                            self.assertEqual(watch._recover(again, record), 0)
                        else:
                            again.recover(confirmed=True, reviewed=again.inspect_recovery())
                        self.assertEqual(dll.seen(), before)
                        self.assertFalse(switch.journal.exists())
                else:
                    self.fail('more writes than expected')

    def test_refused_flag_at_the_start_leaves_everything_as_it_was(self):
        dll = WinINet(manual=MANUAL[1])
        dll.refuse = ('off',)
        switch, before = self.use(dll), dll.seen()
        with self.assertRaisesRegex(sp.ProxyError, '^write_failed$'):
            self.run_session(switch)
        self.assertEqual(dll.seen(), before)
        self.assertFalse(switch.journal.exists())

    def test_refused_flag_at_the_end_still_returns_the_proxy_and_recovery_finishes_later(self):
        for entry in (None, 1):
            with self.subTest(entry=entry):
                dll = WinINet(entry=entry, manual=MANUAL[-1])
                dll.refuse = ('on',)
                switch, before = self.use(dll), dll.seen()
                with self.assertRaises(sp.ProxyError):
                    self.run_session(switch)
                self.assertEqual(dll.seen(), (before[0], 0), 'the address of the closed gateway must not stay')
                self.assertEqual(switch.inspect_recovery().action, 'refresh')
                dll.refuse = ()
                switch.recover(confirmed=True)
                self.assertEqual(dll.seen(), before)
                self.assertFalse(switch.journal.exists())

    def test_detection_turned_on_by_the_owner_during_a_session(self):
        # It was on before as well: the session ends and the original settings return.
        dll = WinINet(manual=MANUAL[1])
        switch, before = self.use(dll), dll.seen()

        def turn_on():
            dll.auto = 8
            return False

        class Wait(threading.Event):
            def wait(self, seconds):
                return turn_on()

        with self.assertRaisesRegex(sp.ProxyError, '^settings_changed$'):
            switch.run(PORT, confirmed=True, stop=Wait(), probe=lambda port: GATEWAY)
        self.assertEqual(dll.seen(), before)
        self.assertFalse(switch.journal.exists())
        # It was off before: that is somebody else's decision, and nothing is written over it.
        dll = WinINet(manual=MANUAL[1], auto=0)
        switch = self.use(dll)
        with self.assertRaisesRegex(sp.ProxyError, '^settings_changed$'):
            switch.run(PORT, confirmed=True, stop=Wait(), probe=lambda port: GATEWAY)
        self.assertEqual((dll.events, dll.auto), (['commit', 39, 37], 8))
        self.assertTrue(switch.journal.exists())

    def test_a_foreign_route_during_recovery_is_refused_even_next_to_our_detection_state(self):
        dll = WinINet(manual=MANUAL[1])
        switch = self.use(dll)
        snapshot = switch.operations.read()
        with switch._guard():
            switch._save(switch._record(snapshot, PORT))
        dll.auto = 0
        dll.values.update(ProxyEnable=encode(1), ProxyServer=encode('other.invalid:80'))
        seen = dll.seen()
        with self.assertRaisesRegex(sp.ProxyError, '^settings_changed$'):
            switch.recover(confirmed=True)
        self.assertEqual(dll.seen(), seen)
        self.assertFalse(dll.events)

    def test_a_program_that_answers_our_notification_is_not_written_over(self):
        """Turning detection off replaces the whole connection, so the settings are read again right before."""
        other = dict(ProxyEnable=1, ProxyServer='other.invalid:80')
        for build in BUILDS:
            for step in (1, 2, 3):                      # after the commit and after each notification
                for values, auto in ((other, 0), (other, 8), (dict(AutoConfigURL='http://pac.invalid'), 4)):
                    with self.subTest(build=build, step=step, values=values, auto=auto):
                        dll = WinINet(build, None, MANUAL[3])
                        switch, point = self.use(dll), dll.point

                        def answer():
                            point()
                            if dll.step == step:
                                dll.values.update({name: encode(value) for name, value in values.items()},
                                                  AutoDetect=encode(auto // 8))
                                dll.auto = auto

                        dll.point = answer
                        with self.assertRaises(sp.ProxyError):
                            self.run_session(switch)
                        self.assertNotIn('flags', [event[0] for event in dll.events if type(event) is tuple])
                        self.assertEqual({name: dll.values[name] for name in values},
                                         {name: encode(value) for name, value in values.items()})
                        self.assertEqual(dll.auto, auto)
                        self.assertTrue(switch.journal.exists())

    def test_detection_that_the_owner_turned_on_after_the_proxy_was_back_is_not_turned_off(self):
        dll = WinINet(manual=MANUAL[3], auto=0)
        switch = self.use(dll)
        with switch._guard():
            switch._save(switch._record(switch.operations.read(), PORT))
        dll.auto = 8
        seen = dll.seen()
        with self.assertRaisesRegex(sp.ProxyError, '^settings_changed$'):
            switch.recover(confirmed=True)
        self.assertEqual((dll.seen(), dll.events), (seen, []))
        self.assertEqual(switch.release().remains, 'none')
        self.assertEqual((dll.seen(), dll.events), (seen, []))

    def test_a_third_route_that_appears_before_the_last_step_stops_it(self):
        old, other = native.ORIGINAL[sp.Windows], sp.Windows.target(PORT + 1)
        with native._native(sp.Windows, TARGET, other) as (operations, api):
            scope = f'windows:{api.scope}:default-lan'
            expected = sp.Snapshot(scope, TARGET, False, False, False, False)
            with self.assertRaisesRegex(sp.ProxyError, '^write_failed$'):
                operations.compare_exchange(expected, old, pending_port=PORT)
            self.assertFalse(api.events)
        # A route that is only in use, not saved, is still ours.
        with native._native(sp.Windows, other, TARGET) as (operations, api):
            self.assertEqual(operations.remains(old, PORT), (scope, 'active'))

    def test_an_entry_that_contradicts_the_flag_is_not_touched(self):
        dll = WinINet(entry=1, auto=0)
        with self.assertRaisesRegex(sp.ProxyError, '^unsupported_settings$'):
            self.run_session(self.use(dll))
        self.assertFalse(dll.events)

    def test_a_leftover_route_is_not_taken_for_the_original_even_with_detection_on(self):
        dll = WinINet(manual=TARGET)
        switch = self.use(dll)
        with self.assertRaisesRegex(sp.ProxyError, '^route_already_present$'):
            self.run_session(switch)
        self.assertFalse(dll.events or switch.journal.exists())

    def test_configuration_script_is_refused_with_its_own_code(self):
        self.enterContext(patch.object(runtime, 'os', SimpleNamespace(name='nt')))
        for change in (dict(auto=4), dict(auto=12), dict(entry='http://pac.invalid/?private')):
            with self.subTest(change=change):
                dll = WinINet(manual=MANUAL[1], auto=change.get('auto', 0))
                if 'entry' in change:
                    dll.values['AutoConfigURL'] = encode(change['entry'])
                before, switch = dll.seen(), self.use(dll)
                manager = runtime.Manager(None, switch.directory, sp.Windows, switch.operations)
                self.addCleanup(manager.close)
                manager._watch = None
                choice = SimpleNamespace(port=PORT, personal=True, probe=lambda port: GATEWAY)
                with patch.object(runtime, 'select', return_value=choice):
                    review = manager.action(dict(action='prepare', allow_public=False))['review']
                    manager.action(dict(action='start', allow_public=False, confirm=True, review=review))
                deadline = time.monotonic() + 5
                while manager.status()['state'] == 'starting' and time.monotonic() < deadline:
                    time.sleep(.01)
                status = manager.status()
                self.assertEqual((status['state'], status['code']), ('error', 'pac_in_use'))
                self.assertNotIn('private', repr(status))
                self.assertEqual((dll.seen(), dll.events, switch.journal.exists()), (before, [], False))

    def test_what_is_left_of_a_session_is_found_in_any_foreign_setting(self):
        ours, detecting = f'127.0.0.1:{PORT}', {'AutoDetect': None}
        for values, auto, before, found in (
                (dict(ProxyEnable=1, ProxyServer='socks=127.0.0.1:1080'), 0, {}, 'none'),
                (dict(ProxyEnable=1, ProxyServer=f'socks={ours}0'), 0, {}, 'none'),
                (dict(ProxyEnable=1, ProxyServer=f'http={ours};https=x.invalid:1'), 0, {}, 'active'),
                (dict(ProxyEnable=0, ProxyServer=TARGET['ProxyServer']), 0, {}, 'saved'),
                (dict(ProxyEnable=1, ProxyServer='x.invalid:1'), 0, detecting, 'saved'),
                (dict(ProxyEnable=1, ProxyServer='x.invalid:1'), 8, detecting, 'none'),
                (dict(ProxyEnable=1, ProxyServer=TARGET['ProxyServer']), 4, {}, 'active'),
                (dict(ProxyEnable=1, ProxyServer='x.invalid:1', AutoConfigURL='http://pac.invalid'), 4, {}, 'none')):
            with self.subTest(values=values, auto=auto):
                dll = WinINet(auto=auto, manual=values)
                operations = self.use(dll).operations
                self.assertEqual(operations.remains(before, PORT), (f'windows:{dll.scope}:default-lan', found))

    def test_the_last_part_of_the_check_for_a_real_windows(self):
        """It runs only on a disposable machine, so its own mistakes have to show here."""
        class Machine(WinINet):
            def get_option(self, handle, option, pointer, size):
                options = pointer._obj
                if options.count != 1:
                    return super().get_option(handle, option, pointer, size)
                enabled = self.values.get('ProxyEnable') == encode(1)
                options.items[0].value.number = (3 if enabled else 1) | self.auto
                return 1

        def value(key, name):
            if name not in dll.values:
                raise FileNotFoundError
            kind, raw = dll.values[name]
            return (int.from_bytes(raw, 'little') if kind == 4 else raw.decode('utf-16-le')[:-1]), kind

        registry = SimpleNamespace(HKEY_CURRENT_USER=1, REG_DWORD=4, QueryValueEx=value,
                                   OpenKey=lambda *_: nullcontext())
        folder = str(paths.PACKAGE.parent / 'packaging' / 'native_checks')
        with patch.object(sys, 'path', [folder, *sys.path]):
            check = importlib.import_module('system_proxy_windows').Windows
        self.enterContext(patch.dict(sys.modules, winreg=registry))
        for build, during in (('separate', False), ('mirror', True), ('reader', False)):
            with self.subTest(build=build):
                dll = Machine(build, None, MANUAL[3])
                self.use(dll)
                before = dll.seen()
                self.assertEqual(check.extra(PORT), dict(detection=True, detection_entry=[False, during, False]))
                self.assertEqual(dll.seen(), before)


if __name__ == '__main__':
    unittest.main()
