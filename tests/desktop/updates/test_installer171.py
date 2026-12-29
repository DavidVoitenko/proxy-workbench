"""Loopback GUI, signed synthetic PE, disposable data and inert Windows adapters."""
from contextlib import contextmanager
import ctypes
import json
from pathlib import Path, PureWindowsPath
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop, macos_events
from proxy_workbench.desktop.updates import desktop as desktop_updates, desktop_install as install
from proxy_workbench.delivery import update_preflight as check, update_preflight_recovery as recovery
from proxy_workbench.network import session_end_windows
from tests.desktop.updates import test_windows_update170 as native
from tests.delivery.test_sign_update import VERSION


class Installer(unittest.TestCase):
    issue = native.WindowsCheck.issue
    result = native.WindowsCheck.result
    probe = native.WindowsCheck.probe
    post = native.WindowsCheck.post
    select = native.WindowsCheck.select
    password = 'synthetic local passphrase'

    def setUp(self):
        # The recovery point lives next to the data directory. Isolate both.
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        with patch.object(tempfile, 'tempdir', str(self.root)):
            native.WindowsCheck.setUp(self)
        self.home = self.home.resolve()
        self.package = self.package.resolve()
        self.machine = SimpleNamespace(quit=Mock(return_value=True), app=self.server.app)
        self.service.catalog.bind_installer(self.machine)
        self.held = set()

        @contextmanager
        def pin(path):
            self.held.add(path)
            try:
                yield
            finally:
                self.held.remove(path)

        self.enterContext(patch.object(install, '_pin', side_effect=pin))
        self.prompt = self.enterContext(patch.object(install, '_dialog', return_value=True))
        self.launch = self.enterContext(patch.object(install, '_launch', return_value=True))

    def request(self):
        native_request = self.select()
        self.post(native_request)
        state = self.result(self.service, code='windows_signature_verified')
        return dict(native_request, action='catalog-install-windows', certificate_sha256=state['certificate_sha256'],
                    install_token=state['install_token'], passphrase=self.password)

    def shutdown(self):
        request = self.request()
        self.post(request)
        self.machine.quit.assert_called_once_with(reason='update')
        self.assertTrue(self.service.status()['catalog']['closing'])
        self.post(request, 400)
        self.launch.assert_not_called()
        for value in (self.password, request['install_token']):
            self.assertNotIn(value, json.dumps(self.service.status()))
            self.assertNotIn(value, (self.home / desktop_updates.STATE_NAME).read_text())
        self.server.close()
        self.server.close = lambda: None  # closing() registered by WindowsCheck
        db.migrate(self.home / db.DB_FILENAME)
        (self.home / 'gui-settings.json').write_text('{"language":"en"}')
        (self.home / desktop.INSTANCE_LOCK_NAME).touch()
        return self.machine._finish_update

    def point(self):
        point, = self.root.glob('pre-update-*.pwr')
        return point

    def test_confirm_rehearse_and_open_once_under_pins(self):
        finish = self.shutdown()

        def dispatch(path):
            point = self.point()
            self.assertEqual(path, self.package)
            self.assertTrue({point, self.package, self.host, self.anchor.resolve(), self.path.resolve(),
                             self.home / db.DB_FILENAME, self.home / 'gui-settings.json'} <= self.held)
            self.assertEqual(len(self.commands), 9)
            text = self.prompt.call_args.args[0]
            self.assertTrue(self.prompt.call_args.kwargs['confirm'])
            for item in (self.package.name, VERSION, native.CERT.lower(), desktop.sha256_file(self.package),
                         str(point), desktop.sha256_file(point)):
                self.assertIn(item, text)
            self.assertNotIn(self.password, text)
            return True

        self.launch.side_effect = dispatch
        self.assertEqual(finish(), 0, self.prompt.call_args_list)
        self.assertEqual(finish(), 1)
        self.launch.assert_called_once_with(self.package)
        self.assertFalse(self.held)
        files, schema, version = recovery._open(self.point().read_bytes(), self.password, self.public)
        self.assertEqual((schema, version), (db.SCHEMA_VERSION, VERSION))
        self.assertEqual(files['gui-settings.json'], b'{"language":"en"}')

    def test_requires_fresh_separate_exact_consent(self):
        request = self.request()
        for delta in (dict(confirm=1), dict(install_token=''), dict(path='untrusted'), dict(version='0.0.0'),
                      dict(certificate_sha256='a'*64), dict(size=float(request['size'])), dict(sha256='a'*64),
                      dict(passphrase=''), dict(passphrase=12)):
            self.post(dict(request, **delta), 400)
        next_request = self.request()
        self.post(request, 400)
        self.now += 86400
        self.post(next_request, 400)
        self.machine.quit.assert_not_called()
        self.launch.assert_not_called()

    def test_concurrent_exit_does_not_arm_install(self):
        self.machine.quit.return_value = False
        self.post(self.request(), 400)
        self.assertFalse(hasattr(self.machine, '_finish_update'))
        self.launch.assert_not_called()

    def test_stop_after_verification_invalidates_the_install_request(self):
        request = self.request()
        (self.home / 'update-rollout.json').write_text(json.dumps(dict(restricted='', stopped=[VERSION])))
        self.post(request, 400)
        status = self.service.catalog.status()
        self.assertFalse(status['available'])
        self.assertNotIn('install_token', status)
        self.machine.quit.assert_not_called()

    def test_stop_during_shutdown_prevents_the_final_handoff(self):
        finish = self.shutdown()
        (self.home / 'update-rollout.json').write_text(json.dumps(dict(restricted='', stopped=[VERSION])))
        self.assertEqual(finish(), 1)
        self.launch.assert_not_called()
        self.assertIn('catalog_unpublished', self.prompt.call_args.args[0])

    def test_cancel_after_backup(self):
        self.prompt.return_value = False
        self.assertEqual(self.shutdown()(), 0)
        self.prompt.assert_called_once()
        self.assertTrue(self.point().is_file())
        self.launch.assert_not_called()

    def test_busy_or_unresolved_writers(self):
        finish = self.shutdown()
        (self.home / (db.DB_FILENAME + '-wal')).touch()
        self.assertEqual(finish(), 1)
        self.assertIn('pending_wal_changes', self.prompt.call_args.args[0])
        self.launch.assert_not_called()

    def test_worker_still_running(self):
        finish = self.shutdown()
        with patch.object(self.machine.app, 'running', return_value=True):
            self.assertEqual(finish(), 1)
        self.assertIn('instance_running', self.prompt.call_args.args[0])
        self.launch.assert_not_called()

    def listen(self):
        """What hears the sign-out of Windows, and what hears the Dock. Both live as long as the process."""
        over = threading.Event()
        library = Mock(mach_msg=Mock(side_effect=lambda *_: over.wait(120) or 1))
        library.AEInstallEventHandler.return_value = 0
        end = session_end_windows.SessionEnd()
        with patch.object(end, '_run', over.wait), patch.object(macos_events, 'sys', SimpleNamespace(platform='darwin')), \
                patch.object(macos_events, '_libraries', return_value=(library, library)):
            end.watch()
            threads = end._thread, macos_events.listen({})
        for thread in threads:
            self.addCleanup(thread.join, 10)
        self.addCleanup(over.set)
        return threads

    def test_what_listens_to_the_system_does_not_stop_the_update(self):
        threads = self.listen()
        finish = self.shutdown()
        began = time.monotonic()
        install._wait_for_shutdown()
        self.assertLess(time.monotonic() - began, 4)        # Nobody waits for a thread that never ends.
        self.assertEqual(finish(), 0, self.prompt.call_args_list)
        self.launch.assert_called_once_with(self.package)
        self.assertTrue(all(thread.is_alive() for thread in threads))

    def test_a_thread_that_still_works_stops_the_update(self):
        self.listen()
        finish, done = self.shutdown(), threading.Event()
        worker = threading.Thread(target=done.wait, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 10)
        self.addCleanup(done.set)
        with patch.object(install, '_wait_for_shutdown'):
            self.assertEqual(finish(), 1)
        self.assertIn('instance_running', self.prompt.call_args.args[0])
        self.launch.assert_not_called()

    def test_rehearsal_must_succeed(self):
        finish = self.shutdown()
        with patch.object(install.rehearsal, 'rehearse_open', return_value={'ready': False}):
            self.assertEqual(finish(), 1)
        self.assertIn('rehearsal_open_failed', self.prompt.call_args.args[0])
        self.launch.assert_not_called()

    def test_tampering_after_final_prompt(self):
        finish = self.shutdown()

        def tamper(text, *, confirm=False):
            if confirm:
                self.point().write_bytes(b'damaged')
            return True

        self.prompt.side_effect = tamper
        self.assertEqual(finish(), 1)
        self.assertIn('changed_during_check', self.prompt.call_args.args[0])
        self.launch.assert_not_called()

    def test_signer_change_even_if_both_certificates_match(self):
        finish = self.shutdown()

        def renew(text, *, confirm=False):
            if confirm:
                self.report[:2] = ['CC' * 32] * 2
            return True

        self.prompt.side_effect = renew
        self.assertEqual(finish(), 1)
        self.assertIn('windows_signature_failed', self.prompt.call_args.args[0])
        self.launch.assert_not_called()

    def test_replaced_host_refused(self):
        finish = self.shutdown()
        self.host.write_bytes(self.host.read_bytes() + b'new')
        self.assertEqual(finish(), 1)
        self.assertIn('changed_during_check', self.prompt.call_args.args[0])
        self.launch.assert_not_called()

    def test_same_size_setup_corruption_with_stale_metadata(self):
        finish = self.shutdown()
        original = self.package.read_bytes()
        stamp = check._stamp(self.package)
        self.package.write_bytes(original[:-1] + b'x')
        actual = check._file_stamp

        def stale(info):
            return stamp if info.st_ino == stamp[1] else actual(info)

        with patch.object(check, '_file_stamp', side_effect=stale):
            self.assertEqual(finish(), 1)
        self.assertIn('artifact_mismatch', self.prompt.call_args.args[0])
        self.launch.assert_not_called()


class ShellAdapter(unittest.TestCase):
    def test_normal_open_without_arguments_and_shell_cancel(self):
        library = Mock()
        library.CoInitializeEx.return_value = 0
        package = PureWindowsPath(r'C:\Private Data\updates\proxy-workbench-8.0.0-windows-x64-setup.exe')
        system = PureWindowsPath(r'C:\Windows\System32')

        def execute(ptr):
            request = ptr._obj
            self.assertEqual(request.lpVerb, 'open')
            self.assertEqual(request.lpFile, str(package))
            self.assertEqual(request.lpDirectory, str(system))
            self.assertIsNone(request.lpParameters)
            self.assertEqual(request.fMask, 0x140)
            self.assertEqual(request.nShow, 1)
            request.hProcess = 123
            return True

        library.ShellExecuteExW.side_effect = execute
        with patch.object(ctypes, 'WinDLL', create=True, return_value=library), \
                patch.object(ctypes, 'get_last_error', create=True, return_value=1223), \
                patch.object(install.win.vpn_local_routes, '_windows_directory', return_value=system):
            self.assertTrue(install._launch(package))
            library.ShellExecuteExW.side_effect = None
            library.ShellExecuteExW.return_value = False
            self.assertFalse(install._launch(package))
        self.assertEqual(library.CoUninitialize.call_count, 2)
        library.CloseHandle.assert_called_once()
