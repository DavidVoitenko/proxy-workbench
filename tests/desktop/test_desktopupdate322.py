"""Approved synthetic handoffs via the ordinary CLI, Desktop and standalone GUI launchers."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop_receipt as receipt
from proxy_workbench.web import app as gui
from proxy_workbench.proxies.jobs import runner as jobrunner
from proxy_workbench.delivery import update_preflight as check
from tests.desktop.updates import test_installer171 as windows
from tests.desktop import test_macos_install177 as apple
from tests.delivery import test_update_preflight_recovery as fixture
from tests.delivery.test_sign_update import VERSION


class FirstLaunch(unittest.TestCase):
    cli = fixture.Recovery.cli
    restore = fixture.Recovery.restore

    def prepare(self, *, mac=False, cancel=False, fail=True):
        app = self.app = apple.MacHandoff() if mac else windows.Installer()
        self.addCleanup(lambda: self.assertTrue(app.doCleanups()))
        app.setUp()
        finish = app.shutdown()
        app.prompt.return_value = not cancel
        if mac:
            probe = app.run.side_effect

            def interrupt(argv, **kwargs):
                result = probe(argv, **kwargs)
                if argv[0] == '/usr/bin/open' and fail:
                    raise OSError('synthetic lost reply')
                return result
            app.run.side_effect = interrupt
        elif fail:
            app.launch.side_effect = OSError('synthetic lost reply')
        self.assertEqual(finish(), int(fail and not cancel), app.prompt.call_args_list)
        if not mac:
            app.report = [windows.native.CERT]
        self.home, self.key, self.password = app.root, app.public, app.password
        self.data, self.point = app.home.resolve(), app.point()
        self.database = self.data / db.DB_FILENAME
        self.digest = desktop.sha256_file(self.point)
        self.target = self.home / 'separate'
        self.folder = self.data / receipt.DIRECTORY
        self.marker = self.folder / receipt.PENDING
        self.assertEqual(self.marker.exists(), not cancel)
        self.assertIn(self.digest, app.prompt.call_args_list[0].args[0])
        app.run.reset_mock()
        app.prompt.reset_mock()
        self.addCleanup(os.umask, os.umask(0o077))

    def inspect(self, key=None):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = __main__.main(['update-preflight', '--inspect-handoff', '--data', str(self.data),
                                    '--publisher-key', key or self.key])
        result = json.loads(out.getvalue())
        self.assertEqual(status, int(not result['ok']), result)
        self.assertFalse(result['applied'] or result['backup_created'])
        for text in (str(self.home), self.key, self.password):
            self.assertNotIn(text, out.getvalue() + err.getvalue())
        return result

    def launch(self, *, standalone=False, interactive=False, success=False):
        args = ['gui'] if standalone else ['--no-tray']
        if not interactive:
            args.append('--no-browser')
        args.extend(['--no-api', '--no-gateway', '--data', str(self.data)])
        with patch.dict(os.environ, {desktop.CACHE_ENV: str(self.home / 'cache'),
                                     desktop.LOGS_ENV: str(self.home / 'logs')}), \
                patch.object(desktop, 'network_fingerprint', return_value=[]), \
                patch.object(desktop.DesktopHost, 'start_platform'), \
                patch.object(desktop.DesktopHost, 'announce_migration', side_effect=AssertionError), \
                patch.object(gui.LocalHTTPServer, 'serve_forever', autospec=True) as serve, \
                patch.object(gui.webbrowser, 'open') as browser, patch.object(jobrunner, 'runner_for') as jobs, \
                patch.object(gui, 'make_server', wraps=gui.make_server) as make, \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            result = __main__.main(args)
        if success:
            self.assertIn(result, (0, None), err.getvalue())
            serve.assert_called_once()
            jobs.assert_called_once()
            self.assertEqual(browser.called, interactive)
            self.assertFalse(self.marker.exists())
            self.assertEqual(len(list(self.folder.glob('started-*'))), 1)
        else:
            self.assertEqual(result, 1)
            make.assert_not_called()
            jobs.assert_not_called()
            browser.assert_not_called()
            self.assertTrue(self.marker.exists())
        self.assertNotIn(str(self.home), err.getvalue())
        self.assertNotIn(self.password, err.getvalue())
        return err.getvalue()

    def test_setup_failure_old_version_cancellation_and_explicit_return(self):
        self.prepare()
        self.app.package.rename(self.home / 'unused')
        for text in (str(self.home), self.key, self.password, self.point.name):
            self.assertNotIn(text, self.marker.read_text())
        before = self.database.read_bytes()
        result = self.inspect()
        self.assertEqual(result['code'], 'previous_version', result)
        self.assertEqual(result['recovery_file'], self.point.name)
        self.assertEqual(result['recovery_sha256'], self.digest)
        self.assertIn('previous_version', self.launch())
        self.app.run.assert_not_called()
        self.app.prompt.assert_not_called()
        self.app.prompt.return_value = False
        self.launch(interactive=True)
        self.app.prompt.assert_called_once()
        self.assertIn(self.digest, self.app.prompt.call_args.args[0])
        self.assertIn(self.point.name, self.app.prompt.call_args.args[0])
        self.assertTrue(self.app.prompt.call_args.kwargs['confirm'])
        self.assertEqual(before, self.database.read_bytes())
        self.app.prompt.return_value = True
        self.launch(interactive=True, success=True)
        self.assertEqual(self.app.prompt.call_count, 2)
        self.app.launch.assert_called_once_with(self.app.package)
        self.assertEqual(self.inspect()['code'], 'no_pending_handoff')

    def test_successful_target_no_second_consent_and_no_stale_gate_after_edits(self):
        self.prepare(fail=False)
        with patch.object(receipt, 'PRODUCT_VERSION', VERSION):
            self.assertEqual(self.inspect()['code'], 'target_version')
            self.launch(success=True)
            self.app.prompt.assert_not_called()
            self.assertEqual(self.app.run.call_count, 2)
            (self.data / 'gui-settings.json').write_text('{}')
            self.app.run.reset_mock()
            self.launch(standalone=True, success=True)
            self.app.run.assert_not_called()
        self.app.launch.assert_called_once()

    def test_interrupted_interface_start_does_not_consume_first_launch(self):
        self.prepare(fail=False)
        original = self.marker.read_bytes()
        write = gui.core.atomic

        def fail_address(path, *args, **kwargs):
            if path.name == 'gui-address.json':
                raise OSError('synthetic interruption')
            return write(path, *args, **kwargs)

        with patch.object(receipt, 'PRODUCT_VERSION', VERSION):
            with patch.object(gui.core, 'atomic', fail_address), self.assertRaises(SystemExit):
                self.launch(standalone=True)
            self.assertEqual(self.marker.read_bytes(), original)
            self.launch(standalone=True, success=True)
        self.app.launch.assert_called_once()

    @unittest.skipIf(os.name == 'nt', 'POSIX disk image staging')
    def test_mac_target_authenticates_running_app_without_mounting_again(self):
        self.prepare(mac=True, fail=False)
        with patch.object(receipt, 'PRODUCT_VERSION', VERSION), patch.object(apple.mac, 'PRODUCT_VERSION', VERSION):
            self.launch(success=True)
        self.assertEqual(len(self.app.opened()), 1)
        self.app.prompt.assert_not_called()
        self.assertEqual(self.app.run.call_count, 2)

    @unittest.skipIf(os.name == 'nt', 'POSIX disk image staging')
    def test_mac_missing_database_before_open_recovers_into_clean_directory(self):
        self.prepare(mac=True)
        self.database.rename(self.home / 'preserved')
        with patch.object(db, 'open_db', side_effect=AssertionError):
            for standalone in (True, False):
                message = self.launch(standalone=standalone)
                self.assertIn('database_required', message)
                self.assertIn(self.point.name, message)
                self.assertIn('--restore-recovery', message)
        result = self.inspect()
        self.assertFalse(result['ok'])
        self.assertEqual(result['code'], 'database_required')
        self.assertEqual(result['next_action'], 'preserve_data_and_restore_separately')
        self.assertEqual(self.restore('0' * 64)['code'], 'pin_mismatch')
        self.assertEqual(self.restore(self.digest)['code'], 'recovery_restored')
        self.assertTrue((self.target / db.DB_FILENAME).exists())
        self.assertFalse(self.database.exists())
        self.assertEqual(len(self.app.opened()), 1)
        self.app.run.assert_not_called()

    def test_changed_data_preserved_and_no_untrusted_native_check(self):
        self.prepare()
        settings = self.data / 'gui-settings.json'
        settings.write_bytes(b'{"language":"ru"}')
        for standalone in (False, True):
            self.assertIn('workspace_changed', self.launch(standalone=standalone))
        self.assertEqual(self.inspect()['code'], 'workspace_changed')
        self.assertEqual(self.restore(self.digest)['code'], 'recovery_restored')
        self.assertEqual((self.target / settings.name).read_bytes(), b'{"language":"en"}')
        self.assertEqual(settings.read_bytes(), b'{"language":"ru"}')
        settings.write_bytes(b'{"language":"en"}')
        journal = self.data / (db.DB_FILENAME + '-wal')
        journal.write_bytes(b'preserve this journal')
        self.assertIn('pending_wal_changes', self.launch(standalone=True))
        self.assertEqual(journal.read_bytes(), b'preserve this journal')
        self.app.run.assert_not_called()

    def test_invalid_key_receipt_and_point_never_scan_neighbouring_backups(self):
        self.prepare()
        self.assertEqual(self.inspect('0' * 64)['code'], 'publisher_key_mismatch')
        with patch.object(check, '_digest', side_effect=AssertionError('unexpected file read')):
            self.point.rename(self.home / 'pre-update-9.9.9-0000000000000000.pwr')
            self.assertEqual(self.inspect()['code'], 'recovery_missing')
            self.point.write_bytes(b'unrelated file')
            self.assertEqual(self.inspect()['code'], 'recovery_changed')
            path = self.folder / receipt.FILE
            saved = json.loads(path.read_bytes())
            saved['pointer']['size'] += 1
            path.write_text(json.dumps(saved))
            self.assertIn('invalid_receipt', self.launch())
        self.app.run.assert_not_called()

    def test_busy_or_racing_workspace_is_never_reported_as_unchanged(self):
        self.prepare()
        lock = self.data / desktop.INSTANCE_LOCK_NAME
        lock.write_bytes(b'active')
        self.assertEqual(self.inspect()['code'], 'instance_running')
        lock.write_bytes(b'')
        original = check._digest

        def race(stream, size):
            if size == self.database.stat().st_size:
                (self.data / 'gui-settings.json').write_text('{}')
            return original(stream, size)

        with patch.object(check, '_digest', side_effect=race):
            self.assertEqual(self.inspect()['code'], 'changed_during_check')
        self.app.run.assert_not_called()

    def test_linked_point_and_marker_prevent_open(self):
        self.prepare()
        for path in (self.point, self.marker):
            duplicate = self.home / ('link-' + path.name)
            os.link(path, duplicate)
            self.assertFalse(self.inspect()['ok'])
            self.assertIn('invalid_receipt', self.launch(standalone=True))
            duplicate.unlink()
        self.app.run.assert_not_called()

    def test_changed_point_during_workspace_check_withholds_hint(self):
        self.prepare()
        original = check._digest

        def race(stream, size):
            if size == self.database.stat().st_size:
                self.point.write_bytes(b'changed')
            return original(stream, size)

        with patch.object(check, '_digest', side_effect=race):
            report = self.inspect()
        self.assertEqual(report['code'], 'changed_during_check')
        self.assertNotIn('recovery_file', report)
        self.assertNotIn('recovery_sha256', report)

    def test_inspection_never_accepts_restore_or_secret_options(self):
        for options in ([], ['--data', 'd', '--restore-to', 'out'], ['--data', 'd', '--passphrase-stdin'],
                        ['--data', 'd', '--confirm-sha256', 'x'], ['--data', 'd', '--resume-restore']):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                __main__.main(['update-preflight', '--inspect-handoff', *options])
            self.assertEqual(exc.exception.code, 2)

    def test_wrong_signer_and_change_during_confirmation_do_not_consume_first_launch(self):
        self.prepare()
        self.app.report = ['CD' * 32]
        self.assertIn('publisher_mismatch', self.launch(interactive=True))
        self.app.prompt.assert_not_called()
        self.app.report = [windows.native.CERT]

        def changed(*args, **kwargs):
            (self.data / 'gui-settings.json').write_text('{}')
            return True

        self.app.prompt.side_effect = changed
        self.assertIn('changed_during_check', self.launch(interactive=True))
        self.assertEqual(self.app.launch.call_count, 1)

    def test_cancel_before_dispatch_leaves_no_first_launch_obligation(self):
        self.prepare(cancel=True)
        self.assertEqual(self.inspect()['code'], 'no_pending_handoff')
        self.assertFalse(receipt.pending(self.data))
        self.app.launch.assert_not_called()
