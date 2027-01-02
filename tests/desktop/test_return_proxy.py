"""The way back after a power cut: one line at the next sign-in, as long as our proxy is in the settings of Windows."""
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench import __main__ as entry
from proxy_workbench.desktop import autostart, host, removal, return_proxy
from proxy_workbench.network import system_proxy as sp, system_proxy_runtime as runtime, system_proxy_windows as win
from tests.network.test_system_proxy_windows136 import GATEWAY, PORT, SyntheticDLLs, encode


class Registry(SyntheticDLLs):
    """The settings of WinINet and beside them the key RunOnce of the same account."""

    HKEY_CURRENT_USER, KEY_QUERY_VALUE, KEY_SET_VALUE, REG_SZ = -2147483647, 1, 2, 1

    def __init__(self):
        super().__init__()
        self.lines, self.refuses, self.on_disk = {}, False, []

    @contextmanager
    def CreateKeyEx(self, root, name, reserved, access):
        assert (root, name, reserved, access & self.KEY_SET_VALUE) == (self.HKEY_CURRENT_USER, return_proxy.KEY, 0, self.KEY_SET_VALUE)
        if self.refuses:
            raise PermissionError(5, 'a rule of the administrator')
        yield 'RunOnce'

    OpenKey = CreateKeyEx

    def SetValueEx(self, key, name, reserved, kind, value):
        if key != 'RunOnce':
            return super().SetValueEx(key, name, reserved, kind, value)
        assert reserved == 0 and kind == self.REG_SZ
        self.lines[name] = value

    def FlushKey(self, key):
        assert key == 'RunOnce'
        self.on_disk.append((dict(self.lines), dict(self.values)))

    def DeleteValue(self, key, name):
        if key != 'RunOnce':
            return super().DeleteValue(key, name)
        if name not in self.lines:
            raise FileNotFoundError(2, name)
        del self.lines[name]


class Case(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data, self.records = self.home / 'My data', self.home / '.proxy-workbench' / 'system-proxy'
        self.native = Registry()
        self.program = self.home / 'proxy-workbench-gui.exe'
        self.program.write_bytes(b'')
        for change in (patch.object(win, '_Native', return_value=self.native),
                       patch.object(runtime, 'default_dir', return_value=self.records),
                       patch.object(runtime, 'native', side_effect=lambda: (sp.Windows, win.Operations())),
                       patch.object(host, 'frozen', return_value=True),
                       patch.object(host, 'resolve_layout', return_value=SimpleNamespace(data=self.data)),
                       patch.object(autostart, '_windows_programs', return_value=(self.program,))):
            self.enterContext(change)
        self.switch = sp.Switch(self.records, sp.Windows, win.Operations())
        self.line = subprocess.list2cmdline([str(self.program), '--return-proxy', '--data', str(self.data)])

    @property
    def kept(self):
        return self.native.lines.get(return_proxy.NAME)

    def run_session(self, look):
        stop = threading.Event()
        stop.wait = lambda seconds: True
        self.switch.run(PORT, confirmed=True, stop=stop, probe=lambda port: GATEWAY, on_active=look)

    def power_cut(self, **before):
        """What is left on the disk and in the registry when everything ends at once."""
        self.native.values.update({name: encode(value) for name, value in before.items()})
        found = dict(self.native.values)
        with self.switch._guard():
            state = self.switch.operations.read()
            self.switch._save(self.switch._record(state, PORT))
            self.assertTrue(self.switch.operations.compare_exchange(state, sp.Windows.target(PORT)))
        self.assertNotEqual(self.native.values, found)
        return found

    def sign_in(self):
        """Windows takes the line out first and starts it then."""
        line = self.native.lines.pop(return_proxy.NAME)
        self.assertEqual(line, self.line)
        with patch.object(return_proxy, 'sys', SimpleNamespace(platform='win32', argv=[])):
            return entry.main(['--return-proxy', '--data', str(self.data)])

    def wish(self, **saved):
        folder = self.data / 'unblock'
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'service.json').write_text(json.dumps(saved), encoding='utf-8')
        (folder / 'service.json').chmod(0o600)


class Line(Case):
    def test_it_is_there_exactly_as_long_as_the_session(self):
        self.assertIsNone(self.kept)
        seen = []
        self.run_session(lambda: seen.append(self.kept))
        self.assertEqual((seen, self.kept), ([self.line], None))

    def test_it_is_on_the_disk_before_the_settings_change(self):
        """Windows keeps its registry in memory for a while, and a power cut takes what is only there."""
        found = dict(self.native.values)
        self.run_session(lambda: self.assertNotEqual(self.native.values, found))
        self.assertEqual(self.native.on_disk, [({return_proxy.NAME: self.line}, found)])
        with patch.object(Registry, 'FlushKey', side_effect=OSError('the disk is busy')):
            self.assertTrue(return_proxy.keep(self.native))
        self.assertEqual(self.kept, self.line)

    def test_a_program_that_was_killed_and_its_watching_process(self):
        from proxy_workbench.network.system_proxy_watch import _recover
        before = self.power_cut(ProxyEnable=0)
        self.assertEqual(self.kept, self.line)
        self.assertEqual(_recover(self.switch, self.switch._load()), 0)
        self.assertEqual((self.native.values, self.kept), (before, None))

    def test_a_session_that_is_given_up(self):
        self.power_cut()
        self.native.values['ProxyServer'] = encode('other.invalid:80')
        plan = self.switch.inspect_release()
        self.switch.release(confirmed=True, reviewed=plan)
        self.assertFalse(self.switch.journal.exists())
        self.assertIsNone(self.kept)

    def test_without_the_line_the_session_works_as_before(self):
        self.native.refuses = True
        seen = []
        self.run_session(lambda: seen.append(self.kept))
        self.assertEqual((seen, self.switch.journal.exists()), ([None], False))
        self.native.refuses = False
        with patch.object(host, 'resolve_layout', return_value=SimpleNamespace(data=self.home / ('x' * 260))):
            self.assertFalse(return_proxy.keep(self.native))        # Windows would cut it and start something else.
        self.assertEqual(self.native.lines, {})

    def test_the_folder_of_this_very_session(self):
        """A terminal can have another folder than the usual one, and its choices are the ones that count."""
        from proxy_workbench.unblock.connection.system_switch import SystemProxy
        other = self.home / 'Another data'
        session = SimpleNamespace(data=other, _op=threading.Lock(), port=PORT, personal=True, open_port=True,
                                  serving=lambda: True, closes=True, unsaved=False)
        manager = SimpleNamespace(switch=self.switch, open=lambda choice: self.power_cut(), status=lambda: dict(state='active'))
        SystemProxy(session, manager).enable(confirmed=True)
        self.assertEqual(self.kept, self.line.replace(str(self.data), str(other)))
        # "Stay offline" of one connection of the terminal is saved nowhere. Then there is no such line at all.
        self.switch._restore(self.switch._load())
        session.unsaved = True
        SystemProxy(session, manager).enable(confirmed=True)
        self.assertTrue(self.switch.journal.exists())
        self.assertIsNone(self.kept)

    def test_from_the_sources_the_file_itself_starts(self):
        with patch.object(host, 'frozen', return_value=False):
            line = return_proxy.command()
        script = Path(return_proxy.__file__).resolve()
        self.assertEqual(line, subprocess.list2cmdline([str(self.program), str(script), '--return-proxy', '--data', str(self.data)]))
        source = script.read_text(encoding='utf-8')
        self.assertLess(source.index('sys.path[0] ='), source.index('import subprocess'))


class SignIn(Case):
    def test_the_former_settings_come_back(self):
        for before in ({}, dict(ProxyEnable=0), dict(ProxyEnable=1, ProxyServer='office.invalid:3128')):
            with self.subTest(before=before):
                found = self.power_cut(**before)
                self.assertEqual(self.sign_in(), 0)
                self.assertEqual((self.native.values, self.native.lines), (found, {}))
                self.assertFalse(self.switch.journal.exists())

    def test_the_proxy_of_another_program_stays(self):
        self.power_cut()
        for foreign in (dict(ProxyEnable=1, ProxyServer='other.invalid:8080'),
                        dict(ProxyEnable=1, ProxyServer=f'http=127.0.0.1:{PORT + 1};https=127.0.0.1:{PORT + 1}')):
            with self.subTest(foreign=foreign):
                self.native.values.update({name: encode(value) for name, value in foreign.items()})
                found = dict(self.native.values)
                self.native.lines[return_proxy.NAME] = self.line
                self.assertEqual(self.sign_in(), 1)
                self.assertEqual((self.native.values, self.native.lines), (found, {}))
                self.assertTrue(self.switch.journal.exists())       # The application tells about it when it is opened.

    def test_nothing_to_do(self):
        self.native.lines[return_proxy.NAME] = self.line
        found = dict(self.native.values)
        self.assertEqual(self.sign_in(), 0)
        self.assertEqual(self.native.values, found)
        self.assertFalse(self.records.exists())             # Not even a folder of ours appears.

    def test_an_open_application_has_the_record(self):
        self.power_cut()
        found = dict(self.native.values)
        with self.switch._guard(), patch('proxy_workbench.network.system_proxy_watch.time.sleep'):
            self.assertEqual(self.sign_in(), 1)
        self.assertEqual(self.native.values, found)

    def test_a_promise_of_the_person_wins(self):
        for options in (dict(hide_address=True), dict(kill_switch=True), dict(shield='two')):
            with self.subTest(options=options):
                self.wish(wanted=True, options=options)
                self.power_cut()
                found = dict(self.native.values)
                self.assertEqual(self.sign_in(), 1)
                self.assertEqual(self.native.values, found)
                # Who has disconnected himself wants the usual way again.
                self.wish(wanted=False, options=options)
                self.native.lines[return_proxy.NAME] = self.line
                self.assertEqual(self.sign_in(), 0)
                self.assertNotEqual(self.native.values, found)
        self.wish(wanted=True, options=dict(country='DE'))
        self.power_cut()
        self.assertEqual(self.sign_in(), 0)

    def test_choices_that_cannot_be_read_count_as_a_promise(self):
        self.wish(wanted=True)
        (self.data / 'unblock' / 'service.json').write_text('{', encoding='utf-8')
        self.power_cut()
        self.assertEqual(self.sign_in(), 1)
        (self.data / 'unblock' / 'service.json').write_text('[]', encoding='utf-8')
        self.native.lines[return_proxy.NAME] = self.line
        self.assertEqual(self.sign_in(), 1)

    def test_choices_on_a_disk_that_is_not_there(self):
        """The data can lie on a stick or behind a password, and Windows signs in without them."""
        self.power_cut()
        found = dict(self.native.values)
        away = self.home / 'a stick that is not there' / 'data'
        self.assertEqual(return_proxy.give_back(away), 1)
        with patch.object(Path, 'lstat', side_effect=PermissionError(5, 'locked')):
            self.assertTrue(return_proxy.closed(self.data))
        self.assertEqual(self.native.values, found)
        # The person has deleted the data himself. Then no wish is left, and the usual way comes back.
        self.assertFalse(self.data.exists())
        self.assertEqual(self.sign_in(), 0)

    def test_a_copy_on_a_stick_opens_no_window_and_prepares_nothing(self):
        from proxy_workbench.desktop.updates import portable_profile
        with patch.object(portable_profile.desktop, 'portable_root', side_effect=AssertionError('looked at the profile')):
            self.assertIsNone(portable_profile.prepare_windows(['--return-proxy', '--data', str(self.home / 'elsewhere')]))

    def test_only_this_one_command(self):
        with patch.object(return_proxy, 'give_back', side_effect=AssertionError('started')):
            with patch.object(return_proxy, 'sys', SimpleNamespace(platform='linux')):
                self.assertEqual(return_proxy.main(['--data', str(self.data)]), 2)
            with patch.object(return_proxy, 'sys', SimpleNamespace(platform='win32')):
                for wrong in ([], ['--data'], ['--port', '80'], ['--data', 'x', 'y']):
                    self.assertEqual(return_proxy.main(wrong), 2)
                self.assertEqual(return_proxy.main(['--data', 'x']), 1)             # A failure shows no window.


class Removal(unittest.TestCase):
    def test_what_lies_outside_of_the_folders_goes_as_well(self):
        calls, folder = [], removal.__package__ + '.'
        modules = {folder + 'one': SimpleNamespace(left_over=lambda: calls.append('line') or []),
                   folder + 'two': SimpleNamespace(left_over=lambda: ['a registration']),
                   folder + 'three': SimpleNamespace(left_over=lambda: 1 / 0)}
        with (patch.object(removal, 'OUTSIDE', (('proxy', 'one'), ('links', 'two'), ('helper', 'three'), ('later', 'four'))),
              patch.object(removal.importlib.util, 'find_spec', modules.get),
              patch.object(removal.importlib, 'import_module', modules.__getitem__)):
            self.assertEqual(removal.outside(), ['a registration', 'helper'])
            self.assertEqual(calls, ['line'])
            removal.outside(waiting=('proxy',))
            self.assertEqual(calls, ['line'])       # The record is still needed, and so is its way back.
        self.assertIn(('proxy', 'return_proxy'), removal.OUTSIDE)

    def test_the_file_of_a_linux_desktop_goes_too(self):
        from proxy_workbench import network
        called = []
        own = SimpleNamespace(forget=lambda: called.append(True))
        with patch.object(return_proxy, 'sys', SimpleNamespace(platform='linux')), \
                patch.dict(sys.modules, {'proxy_workbench.network.linux_next_login': own}), \
                patch.object(network, 'linux_next_login', own, create=True):
            self.assertEqual(return_proxy.left_over(), [])
        self.assertEqual(called, [True])

    def test_everything_goes_only_when_this_is_gone_too(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp).resolve() / 'data'
            for left, done in (([], True), (['something'], False)):
                layout = SimpleNamespace(data=folder, cache=folder / 'cache', logs=folder / 'logs', portable=True)
                with patch.object(removal, 'outside', return_value=left) as outside, patch.object(removal, 'older', return_value=[]):
                    result = removal.Farewell(layout, waiting=('dns',)).erase(home=temp)
                self.assertEqual((result['done'], result['left']), (done, left))
                outside.assert_called_once_with(('dns',))


if __name__ == '__main__':
    unittest.main()
