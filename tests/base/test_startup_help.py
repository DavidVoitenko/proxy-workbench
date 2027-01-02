"""Launch failures of the desktop host and the interface, without starting either."""
from contextlib import redirect_stderr, redirect_stdout
import errno
import io
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__ as entry
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.checks import engine as proxytool
from proxy_workbench.base import startup_help
from tests.support.offline_guard import offline_network


SECRET = 'fixture-secret-token-7731'
PRIVATE = '/private/fixture-user/data-folder'


def no_real_alerts(test):
    """Every native adapter fails the test: nothing may open a real window or run osascript."""
    def refuse(*args, **kwargs):
        raise AssertionError('a real native alert was requested')
    test.enterContext(patch.dict(startup_help.NATIVE_ALERTS, {'win32': refuse, 'darwin': refuse}, clear=True))


class WinError(OSError):
    """An OSError carrying a Windows code, which POSIX builds never set."""

    def __init__(self, winerror):
        super().__init__(errno.EINVAL, f'{SECRET} {PRIVATE}')
        self.winerror = winerror


class ClassifyTests(unittest.TestCase):
    def code(self, exc):
        advice = startup_help.classify(exc)
        return advice and advice.code

    def test_expected_causes(self):
        cases = {
            ModuleNotFoundError(f"No module named 'httpx' {SECRET}", name='httpx'): 'STARTUP_DEPENDENCY_MISSING',
            ImportError('cannot import', name='cryptography.hazmat.bindings'): 'STARTUP_DEPENDENCY_MISSING',
            PermissionError(errno.EACCES, SECRET, PRIVATE): 'STARTUP_ACCESS_DENIED',
            OSError(errno.EROFS, SECRET): 'STARTUP_ACCESS_DENIED',
            OSError(errno.EADDRINUSE, SECRET): 'STARTUP_ADDRESS_IN_USE',
            OSError(errno.ENOSPC, SECRET): 'STARTUP_DISK_FULL',
            WinError(10048): 'STARTUP_ADDRESS_IN_USE',
            WinError(10013): 'STARTUP_ACCESS_DENIED',
            WinError(112): 'STARTUP_DISK_FULL',
            sqlite3.OperationalError(f'unable to open database file {PRIVATE}'): 'STARTUP_DATABASE',
            sqlite3.DatabaseError('file is not a database'): 'STARTUP_DATABASE',
            db.DbCorruptError(db.E_DB_CORRUPT, SECRET, path=PRIVATE): 'STARTUP_DATABASE',
            db.DbError(db.E_MIGRATION_FAILED, SECRET, path=PRIVATE): 'STARTUP_DATABASE',
            db.DbVersionError(db.E_VERSION_AHEAD, SECRET): 'STARTUP_DATABASE_NEWER',
            db.DbForeignError(db.E_FOREIGN_DB, SECRET): 'STARTUP_DATABASE_FOREIGN',
        }
        for exc, code in cases.items():
            with self.subTest(exc=type(exc).__name__, code=code):
                self.assertEqual(self.code(exc), code)
                text = startup_help.message(startup_help.classify(exc), ['--data', PRIVATE])
                self.assertNotIn(SECRET, text)
                self.assertNotIn(PRIVATE, text)
                self.assertIn('doctor --data', text)

    def test_a_full_disk_is_named_also_when_the_database_met_it(self):
        for number in (sqlite3.SQLITE_FULL, sqlite3.SQLITE_IOERR_SHMSIZE):
            full = sqlite3.OperationalError('disk I/O error')
            full.sqlite_errorcode = number
            wrapped = db.DbCorruptError(db.E_DB_CORRUPT, SECRET)
            wrapped.__cause__ = full
            for exc in (full, wrapped):
                self.assertEqual(self.code(exc), 'STARTUP_DISK_FULL')
        broken = sqlite3.OperationalError('disk I/O error')
        broken.sqlite_errorcode = sqlite3.SQLITE_IOERR_WRITE        # A full disk never gives this one.
        self.assertEqual(self.code(broken), 'STARTUP_DATABASE')
        self.assertIsNone(self.code(RuntimeError(SECRET)))

    def test_a_database_that_does_not_open_on_a_full_disk(self):
        """Windows gives SQLite no better reason, and "close other copies" helped nobody who only had to free some space."""
        refused = sqlite3.OperationalError('unable to open database file')
        for free, code in ((0, 'STARTUP_DISK_FULL'), (2 ** 30, 'STARTUP_DATABASE')):
            with patch.dict(os.environ, PROXY_WORKBENCH_DATA='/data'), \
                    patch.object(startup_help.shutil, 'disk_usage', return_value=Mock(free=free)) as asked:
                self.assertEqual(self.code(refused), code)
                self.assertEqual(self.code(db.DbCorruptError(db.E_DB_CORRUPT, SECRET, path=PRIVATE)), code)
            asked.assert_called_with('/data')
        with patch.dict(os.environ, PROXY_WORKBENCH_DATA=str(Path(PRIVATE) / 'no such folder')):
            self.assertEqual(self.code(refused), 'STARTUP_DATABASE')

    def test_programming_errors_and_control_flow_are_not_explained(self):
        for exc in (RuntimeError(SECRET), ValueError(SECRET), TypeError(), KeyError('x'),
                    AttributeError('x'), FileNotFoundError(errno.ENOENT, SECRET),
                    ModuleNotFoundError("No module named 'proxy_workbench.nope'", name='proxy_workbench.nope'),
                    ModuleNotFoundError("No module named 'pystray'", name='pystray'),
                    ImportError('circular import'),
                    sqlite3.ProgrammingError('closed'), sqlite3.IntegrityError('constraint'),
                    sqlite3.InterfaceError('binding'),
                    db.DbError(db.E_PATH_CONFLICT, 'unsafe identifier'),
                    OSError(112, 'host is down'),  # EHOSTDOWN on Linux, not a full disk
                    SystemExit(0), SystemExit(2), KeyboardInterrupt()):
            with self.subTest(exc=repr(exc)):
                self.assertIsNone(startup_help.classify(exc))

    def test_doctor_command_matches_the_launch(self):
        with patch.object(sys, 'argv', ['/somewhere/proxy_workbench/__main__.py']):
            self.assertEqual(startup_help.doctor_command(), 'python -m proxy_workbench doctor')
        with patch.object(sys, 'argv', ['/somewhere/bin/proxy-workbench']):
            self.assertEqual(startup_help.doctor_command(['--data=x']), 'proxy-workbench doctor --data …')
        with patch.object(sys, 'frozen', True, create=True), patch.object(os, 'name', 'nt'):
            self.assertEqual(startup_help.doctor_command(), 'proxy-workbench-cli.exe doctor')

    def test_report_respects_traceback_switch(self):
        exc = PermissionError(errno.EACCES, SECRET)
        with patch.dict(os.environ, {startup_help.TRACEBACK_ENV: '1'}), \
                patch.object(startup_help, 'show_native') as native, patch.object(sys, 'stderr', None):
            self.assertIsNone(startup_help.report(exc, stream=io.StringIO()))
            self.assertIsNone(startup_help.report(exc))
        native.assert_not_called()


class WindowlessTests(unittest.TestCase):
    """``console=False`` / ``pythonw`` (stderr is None) and a Finder-started frozen macOS app."""

    def setUp(self):
        no_real_alerts(self)
        self.enterContext(patch.dict(os.environ, {startup_help.TRACEBACK_ENV: ''}))
        self.native = self.enterContext(patch.object(startup_help, 'show_native', return_value=True))

    def test_missing_console_shows_native_alert(self):
        with patch.object(sys, 'stderr', None):
            code = startup_help.report(PermissionError(errno.EACCES, SECRET, PRIVATE), ['--data', PRIVATE])
        self.assertEqual(code, startup_help.EXIT_CODE)
        self.native.assert_called_once()
        caption, text = self.native.call_args.args
        self.assertEqual(caption, startup_help.title())
        self.assertIn('STARTUP_ACCESS_DENIED', text)
        self.assertIn('doctor --data …', text)
        for shown in (caption, text):
            self.assertNotIn(SECRET, shown)
            self.assertNotIn(PRIVATE, shown)

    def test_alert_that_cannot_be_shown_keeps_the_crash(self):
        self.native.return_value = False
        with patch.object(sys, 'stderr', None):
            self.assertIsNone(startup_help.report(OSError(errno.EADDRINUSE, SECRET)))

    def test_unknown_errors_never_reach_the_alert(self):
        with patch.object(sys, 'stderr', None):
            for exc in (RuntimeError(SECRET), SystemExit(0), KeyboardInterrupt()):
                self.assertIsNone(startup_help.report(exc))
        self.native.assert_not_called()

    def test_console_and_explicit_stream_do_not_alert(self):
        out = io.StringIO()
        self.assertEqual(startup_help.report(OSError(errno.ENOSPC, SECRET), stream=out), 1)
        self.assertIn('STARTUP_DISK_FULL', out.getvalue())
        err = io.StringIO()
        with patch.object(sys, 'stderr', err):
            self.assertEqual(startup_help.report(OSError(errno.ENOSPC, SECRET)), 1)
        self.assertIn('STARTUP_DISK_FULL', err.getvalue())
        self.native.assert_not_called()

    def test_frozen_macos_app_off_a_terminal_alerts_and_still_logs(self):
        class Tty(io.StringIO):
            def isatty(self):
                return True

        with patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'platform', 'darwin'):
            log = io.StringIO()
            with patch.object(sys, 'stderr', log):
                self.assertEqual(startup_help.report(OSError(errno.EADDRINUSE, SECRET)), 1)
            self.assertIn('STARTUP_ADDRESS_IN_USE', log.getvalue())
            self.native.assert_called_once()
            self.native.reset_mock()
            terminal = Tty()
            with patch.object(sys, 'stderr', terminal):
                self.assertEqual(startup_help.report(OSError(errno.EADDRINUSE, SECRET)), 1)
            self.assertIn('STARTUP_ADDRESS_IN_USE', terminal.getvalue())
            self.native.assert_not_called()

    def test_has_console(self):
        self.assertFalse(startup_help.has_console(None))
        self.assertTrue(startup_help.has_console(io.StringIO()))
        with patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'platform', 'win32'):
            self.assertTrue(startup_help.has_console(io.StringIO()))

    def test_entry_point_without_console(self):
        with patch.object(sys, 'stderr', None), patch.object(desktop, 'main', side_effect=OSError(errno.EADDRINUSE, SECRET)):
            self.assertEqual(entry.main([]), startup_help.EXIT_CODE)
        self.assertIn('STARTUP_ADDRESS_IN_USE', self.native.call_args.args[1])
        self.native.reset_mock()
        with patch.object(sys, 'stderr', None), patch.object(gui, 'main', side_effect=RuntimeError(SECRET)):
            with self.assertRaises(RuntimeError):
                entry.main(['gui'])
        missing = ModuleNotFoundError("No module named 'httpx'", name='httpx')
        with patch.object(sys, 'stderr', None), patch.object(entry, 'resolve', side_effect=missing):
            with self.assertRaises(ModuleNotFoundError):
                entry.main(['scan'])  # the CLI and the frozen worker are never shown a window
            self.native.assert_not_called()
            self.assertEqual(entry.main([]), 1)
        self.assertIn('httpx', self.native.call_args.args[1])


class NativeAdapterTests(unittest.TestCase):
    """The adapters themselves, driven by stand-ins: no dialog, no process, no DLL."""

    HOSTILE = 'He said "hi" \\ end tell & do shell script "x"; $(id) `id` %s\n second line'

    def setUp(self):
        no_real_alerts(self)

    def test_macos_passes_text_as_arguments_without_shell(self):
        calls = []

        def run(command, **kwargs):
            calls.append((command, kwargs))
            return subprocess.CompletedProcess(command, 0)

        self.assertTrue(startup_help._mac_alert('Title "x"', self.HOSTILE, run=run))
        (command, kwargs), = calls
        self.assertEqual(command[0], '/usr/bin/osascript')
        self.assertEqual(command[-2:], ['Title "x"', self.HOSTILE])
        script = command[1:-2]
        self.assertEqual(script[::2], ['-e'] * len(startup_help._MAC_SCRIPT))
        self.assertEqual(tuple(script[1::2]), startup_help._MAC_SCRIPT)
        self.assertFalse(any('hi' in line or 'Title' in line for line in script))
        self.assertIs(kwargs['shell'], False)
        self.assertEqual(kwargs['stdin'], subprocess.DEVNULL)
        self.assertGreater(kwargs['timeout'], startup_help.ALERT_GIVE_UP_SECONDS)
        self.assertLess(kwargs['timeout'], 300)
        self.assertIn(f'giving up after {startup_help.ALERT_GIVE_UP_SECONDS}', ' '.join(startup_help._MAC_SCRIPT))
        self.assertFalse(startup_help._mac_alert('t', 'x', run=lambda c, **k: subprocess.CompletedProcess(c, 1)))

    def test_windows_message_box_gets_text_verbatim(self):
        class User32:
            result = 1

            def __init__(self):
                self.calls = []

            def MessageBoxW(self, *args):
                self.calls.append(args)
                return self.result

        user32 = User32()
        self.assertTrue(startup_help._windows_alert('Title', self.HOSTILE, user32=user32))
        self.assertEqual(user32.calls, [(None, self.HOSTILE, 'Title', startup_help._MESSAGE_BOX_FLAGS)])
        self.assertTrue(startup_help._MESSAGE_BOX_FLAGS & 0x10)  # MB_ICONERROR
        user32.result = 0
        self.assertFalse(startup_help._windows_alert('Title', 'x', user32=user32))

    def test_show_native_picks_adapter_and_contains_its_failures(self):
        seen = []
        with patch.dict(startup_help.NATIVE_ALERTS, {'win32': lambda c, t: seen.append(('win', c, t)) or True,
                                                     'darwin': lambda c, t: seen.append(('mac', c, t)) or True}):
            self.assertTrue(startup_help.show_native('c', 't', platform='win32'))
            self.assertTrue(startup_help.show_native('c', 't', platform='darwin'))
        self.assertEqual(seen, [('win', 'c', 't'), ('mac', 'c', 't')])
        self.assertFalse(startup_help.show_native('c', 't', platform='linux'))
        for failure in (OSError('no gui'), FileNotFoundError(2, 'osascript'), AttributeError('windll'),
                        subprocess.TimeoutExpired('osascript', 1)):
            with self.subTest(failure=type(failure).__name__), \
                    patch.dict(startup_help.NATIVE_ALERTS, {'darwin': Mock(side_effect=failure)}):
                self.assertFalse(startup_help.show_native('c', 't', platform='darwin'))

    def test_module_stays_free_of_shell_and_third_party_alerts(self):
        source = Path(startup_help.__file__).read_text(encoding='utf-8')
        self.assertNotIn('shell=True', source)
        self.assertNotIn('os.system', source)


class EntryTests(unittest.TestCase):
    def setUp(self):
        no_real_alerts(self)
        self.attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, self.attempts, [])
        self.enterContext(patch.dict(os.environ, {startup_help.TRACEBACK_ENV: ''}))

    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = entry.main(argv)
        text = out.getvalue() + err.getvalue()
        self.assertNotIn(SECRET, text)
        self.assertNotIn(PRIVATE, text)
        self.assertNotIn('Traceback', text)
        return code, err.getvalue()

    def test_desktop_launch_failures_become_advice(self):
        failures = (PermissionError(errno.EACCES, SECRET, PRIVATE), OSError(errno.EADDRINUSE, SECRET),
                    sqlite3.OperationalError(f'database is locked {PRIVATE}'),
                    ModuleNotFoundError(f"No module named 'keyring' {SECRET}", name='keyring'))
        for exc in failures:
            with self.subTest(exc=type(exc).__name__), patch.object(desktop, 'main', side_effect=exc) as host:
                code, err = self.run_main([])
                host.assert_called_once_with([])
                self.assertEqual(code, startup_help.EXIT_CODE)
                self.assertIn(startup_help.classify(exc).code, err)
                self.assertIn('doctor', err)

    def test_interface_launch_failures_become_advice(self):
        argv = ['gui', '--data', PRIVATE, '--no-browser']
        with patch.object(gui, 'main', side_effect=db.DbVersionError(db.E_VERSION_AHEAD, SECRET, path=PRIVATE)):
            code, err = self.run_main(argv)
        self.assertEqual(code, 1)
        self.assertIn('STARTUP_DATABASE_NEWER', err)
        self.assertIn('doctor --data …', err)
        with patch.object(gui, 'main', side_effect=OSError(errno.EADDRINUSE, SECRET)) as interface:
            code, err = self.run_main(['--no-desktop', '--port', '9'])
        interface.assert_called_once_with(['--port', '9'])
        self.assertIn('STARTUP_ADDRESS_IN_USE', err)

    def test_normal_results_and_control_flow_are_unchanged(self):
        with patch.object(desktop, 'main', return_value=2):
            self.assertEqual(entry.main(['--status']), 2)
        with patch.object(gui, 'main', return_value=None):
            self.assertIsNone(entry.main(['gui']))
        for exc in (SystemExit(0), SystemExit(3), SystemExit('own message'), KeyboardInterrupt()):
            with self.subTest(exc=repr(exc)), patch.object(desktop, 'main', side_effect=exc):
                with self.assertRaises(type(exc)) as raised:
                    entry.main([])
                self.assertIs(raised.exception, exc)

    def test_interface_help_still_exits_through_argparse(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit) as raised:
            entry.main(['gui', '--help'])
        self.assertEqual(raised.exception.code, 0)
        self.assertIn('--no-browser', out.getvalue())

    def test_programming_errors_keep_their_traceback(self):
        for exc in (RuntimeError(SECRET), sqlite3.ProgrammingError('closed'),
                    ModuleNotFoundError("No module named 'proxy_workbench.nope'", name='proxy_workbench.nope')):
            for target, argv in ((desktop, []), (gui, ['gui'])):
                with self.subTest(exc=repr(exc), argv=argv), patch.object(target, 'main', side_effect=exc):
                    with self.assertRaises(type(exc)) as raised:
                        entry.main(argv)
                    self.assertIs(raised.exception, exc)

    def test_traceback_switch_reraises_expected_failures(self):
        exc = PermissionError(errno.EACCES, SECRET)
        with patch.dict(os.environ, {startup_help.TRACEBACK_ENV: '1'}), patch.object(desktop, 'main', side_effect=exc):
            with self.assertRaises(PermissionError):
                entry.main([])

    def test_cli_and_worker_failures_are_left_alone(self):
        exc = PermissionError(errno.EACCES, SECRET)
        with patch.object(proxytool, 'main', side_effect=exc):
            with self.assertRaises(PermissionError):
                entry.main(['scan', '--data', PRIVATE])

    def test_missing_dependency_during_routing(self):
        missing = ModuleNotFoundError("No module named 'httpx'", name='httpx')
        with patch.object(entry, 'resolve', side_effect=missing), \
                patch.object(desktop, 'main', side_effect=AssertionError('launched')):
            code, err = self.run_main([])
            self.assertEqual(code, 1)
            self.assertIn('STARTUP_DEPENDENCY_MISSING', err)
            self.assertIn('httpx', err)
            code, err = self.run_main(['gui', '--no-browser'])
            self.assertEqual(code, 1)
            # A possible CLI verb, including the frozen worker, keeps the old failure.
            with self.assertRaises(ModuleNotFoundError):
                entry.main(['scan'])
            with self.assertRaises(ModuleNotFoundError):
                entry.main(['--workers', '8', 'run'])

    def test_module_launch_without_httpx_prints_advice_not_traceback(self):
        # The desktop and interface are replaced by stubs, so nothing real can open.
        script = """import runpy, sys, types
sys.modules['httpx'] = None
for name in ('proxy_workbench.desktop.host', 'proxy_workbench.web.app'):
    stub = types.ModuleType(name)
    def main(argv=None):
        raise AssertionError('real launch reached')
    stub.main = main
    sys.modules[name] = stub
sys.argv = ['proxy-workbench']
runpy.run_module('proxy_workbench', run_name='__main__')
"""
        env = dict(os.environ, PROXY_WORKBENCH_LANG='en')
        env.pop(startup_help.TRACEBACK_ENV, None)
        child = subprocess.run([sys.executable, '-c', script], cwd=Path(__file__).resolve().parents[2], env=env,
                               text=True, capture_output=True, timeout=60, encoding='utf-8')
        self.attempts.collect_children()
        self.assertEqual(child.returncode, 1, child.stderr)
        self.assertNotIn('Traceback', child.stderr)
        self.assertNotIn('real launch reached', child.stderr)
        self.assertIn('Required component httpx is missing.', child.stderr)
        self.assertIn('doctor', child.stderr)
        self.assertIn('STARTUP_DEPENDENCY_MISSING', child.stderr)


if __name__ == '__main__':
    unittest.main()
