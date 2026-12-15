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
from unittest.mock import patch

from proxy_workbench import __main__ as entry, db, desktop, gui, proxytool, startup_help
from tests.offline_guard import offline_network


SECRET = 'fixture-secret-token-7731'
PRIVATE = '/private/fixture-user/data-folder'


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

    def test_report_respects_traceback_switch_and_missing_console(self):
        exc = PermissionError(errno.EACCES, SECRET)
        with patch.dict(os.environ, {startup_help.TRACEBACK_ENV: '1'}):
            self.assertIsNone(startup_help.report(exc, stream=io.StringIO()))
        with patch.dict(os.environ, {startup_help.TRACEBACK_ENV: ''}), patch.object(sys, 'stderr', None):
            self.assertIsNone(startup_help.report(exc))


class EntryTests(unittest.TestCase):
    def setUp(self):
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
for name in ('proxy_workbench.desktop', 'proxy_workbench.gui'):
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
        child = subprocess.run([sys.executable, '-c', script], cwd=Path(__file__).resolve().parents[1], env=env,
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
