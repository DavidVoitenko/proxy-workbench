"""Loopback Windows handoff and recovery from an inert copy of the previous GUI."""
from contextlib import closing
import json
import os
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop_windows as win
from tests.desktop import test_desktop_recovery183 as previous
from tests.desktop.updates import test_installed182 as installed
from tests.support.web_support import ServerFixture


class PreviousDesktop(unittest.TestCase):
    prepare = installed.Installation.prepare
    status = previous.DesktopRecovery.status
    post = previous.DesktopRecovery.post

    def setUp(self):
        self.prepare()
        self.original = self.case.host.read_bytes()

    def backup(self):
        return self.case.point().with_suffix('') / 'proxy-workbench-gui.exe'

    def interrupt(self):
        case = self.case
        observed = []

        def lost_launch_result(package):
            copy = self.backup()
            observed.append((copy in case.held, copy.read_bytes(), self.path in case.held))
            raise OSError('synthetic interruption')

        case.launch.side_effect = lost_launch_result
        self.assertEqual(self.finish(), 1)
        self.assertEqual(observed, [(True, self.original, True)])
        self.assertEqual(case.host.read_bytes(), self.original)
        copy = self.backup()
        self.assertFalse(os.path.samefile(copy, case.host))
        self.assertEqual(list(copy.parent.iterdir()), [copy])
        self.assertEqual(copy.stat().st_nlink, 1)
        if os.name == 'posix':
            self.assertFalse((copy.stat().st_mode | copy.parent.stat().st_mode) & 0o077)
        approval = case.prompt.call_args_list[0].args[0]
        self.assertIn(str(copy), approval)
        self.assertIn(desktop.sha256_file(copy), approval)
        self.assertNotIn(str(copy), self.path.read_text())
        self.point = case.point()
        # Simulate setup replacing the installed file after the old process has exited.
        case.host.write_bytes(b'incomplete replacement')
        self.assertEqual(copy.read_bytes(), self.original)
        win.sys.executable = str(copy)
        case.report = [installed.windows.native.CERT]
        (case.home / 'gui-settings.json').write_bytes(b'{"language":"ru"}')

    def restart(self):
        case = self.case
        server = self.enterContext(closing(ServerFixture(case.home)))
        self.client = server.client
        self.catalog = server.app.version_notice.catalog
        layout = desktop.Layout(case.home, case.home, case.home, 'per-user', case.home, '')
        with patch.object(desktop, 'journal'), patch.object(desktop, 'network_fingerprint', return_value=[]), \
                patch.object(desktop, 'sys', platform='win32'), patch.object(desktop, 'frozen', return_value=True):
            host = desktop.DesktopHost(layout, platform='win32', tray=False)
            host.adopt(server.server)
            state = self.status()
        self.assertEqual(case.commands[-2], [str(case.tool), 'verify', '/pa', str(self.backup())])
        self.assertNotIn('restore_state', state)
        self.assertFalse(list(case.root.glob('recovered-*')))
        case.launch.assert_called_once_with(case.package)
        return state

    def recover(self, state):
        self.assertEqual(state['code'], 'previous')
        self.post(dict(action='catalog-restore', confirm=True, restore_token=state['restore_token'],
                       point_id=self.point.stem.split('-')[-1], sha256=desktop.sha256_file(self.point),
                       passphrase=self.case.password))
        return self.status()

    def test_return_from_saved_gui_without_install_or_data_overwrite(self):
        self.interrupt()
        state = self.restart()
        case = self.case
        before = desktop.sha256_file(case.home / db.DB_FILENAME)
        restored = self.recover(state)
        self.assertEqual(restored['restore_state'], 'done')
        folder = case.root / restored['folder']
        self.assertEqual((folder / 'gui-settings.json').read_bytes(), b'{"language":"en"}')
        self.assertEqual((case.home / 'gui-settings.json').read_bytes(), b'{"language":"ru"}')
        self.assertEqual(desktop.sha256_file(case.home / db.DB_FILENAME), before)
        self.assertEqual(case.host.read_bytes(), b'incomplete replacement')
        self.assertEqual(self.backup().read_bytes(), self.original)
        case.launch.assert_called_once()

    def test_different_bytes_even_with_same_signer_and_version(self):
        self.interrupt()
        self.backup().write_bytes(self.original[:-1] + b'x')
        result = self.restart()
        self.assertEqual(result['code'], 'unverified')
        self.assertNotIn('restore_token', result)

    def test_edited_receipt_cannot_override_the_encrypted_identity(self):
        self.interrupt()
        self.backup().write_bytes(self.original + b'other signed build')
        doc = json.loads(self.path.read_bytes())
        doc['previous_gui_sha256'] = desktop.sha256_file(self.backup())
        self.path.write_text(json.dumps(doc))
        self.assertEqual(self.recover(self.restart())['restore_state'], 'failed')
        self.assertFalse(list(self.case.root.glob('recovered-*')))

    def test_wrong_signer_refuses_even_exact_bytes(self):
        self.interrupt()
        self.case.report = ['CD' * 32]
        result = self.restart()
        self.assertEqual(result['code'], 'publisher_mismatch')
        self.assertNotIn('restore_token', result)

    def test_existing_fallback_is_never_replaced(self):
        def occupy(message, *, confirm=False):
            if confirm:
                self.backup().parent.mkdir()
                self.backup().write_bytes(b'owner file')
            return True

        self.case.prompt.side_effect = occupy
        self.assertEqual(self.finish(), 1)
        self.assertEqual(self.backup().read_bytes(), b'owner file')
        self.assertFalse(self.path.exists())
        self.assertEqual(self.case.host.read_bytes(), self.original)
        self.case.launch.assert_not_called()

    def test_cancel_keeps_only_the_data_point(self):
        self.case.prompt.return_value = False
        self.assertEqual(self.finish(), 0)
        self.assertFalse(self.backup().parent.exists())
        self.assertFalse(self.path.exists())
        self.case.launch.assert_not_called()
