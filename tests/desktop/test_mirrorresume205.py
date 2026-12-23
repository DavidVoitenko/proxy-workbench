"""Stop a disposable Desktop during recovery and retry from a new loopback session."""
from contextlib import closing
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop as updates
from proxy_workbench.delivery import update_preflight as check, update_preflight_recovery as recovery
from tests.desktop import test_desktop_recovery183 as previous
from tests.desktop.updates import test_desktop_updates as common
from tests.desktop.updates import test_installed182 as installed
from tests.delivery import test_windows_recovery195 as windows
from tests.support.offline_guard import offline_network
from tests.support.web_support import ServerFixture


def _interrupt(root, platform, phase):
    # All temporary directories belong to the parent test, even on os._exit.
    tempfile.tempdir = root
    client = previous.DesktopRecovery()
    client.start(platform)
    write = recovery.transfer._write_exclusive

    def partial(fd, folder, name, content, created):
        if name == db.DB_FILENAME:
            write(fd, folder, name, content[:41], created)
            os._exit(73)
        write(fd, folder, name, content, created)

    if phase == 'partial':
        recovery.transfer._write_exclusive = partial
    elif phase == 'published':
        recovery.file_vault._sync_directory = lambda path: os._exit(73)
    client.post(client.request)
    raise AssertionError(client.status().get('restore_state'))


class Resume(unittest.TestCase):
    def restart(self, platform, phase):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        command = [sys.executable, '-B', '-c', 'from tests.desktop.test_mirrorresume205 import _interrupt; '
                   'import sys; _interrupt(*sys.argv[1:])', root, platform, phase]
        result = subprocess.run(command, cwd=Path(__file__).resolve().parents[2], capture_output=True, timeout=40)
        self.assertEqual(result.returncode, 73, result.stderr)
        receipt, = root.glob('*/*/.desktop-install/last.json')
        self.home = receipt.parent.parent
        self.root = self.home.parent
        self.point, = self.root.glob('pre-update-*.pwr')
        digest = desktop.sha256_file(self.point)
        self.marker = receipt.parent / ('restore-' + digest)
        self.assertRegex(self.marker.read_text(), '^[a-f0-9]{80}$')
        self.enterContext(offline_network())
        if platform == 'darwin':
            common.SignedUpdates.mac_probes(self)
            self.enterContext(patch.object(check, 'sys', platform='darwin'))
            self.enterContext(patch.object(check.platform, 'machine', return_value='arm64'))
            password = installed.apple.MacHandoff.password
        else:
            # The installed GUI was damaged. Use the independent saved executable.
            (self.home / 'proxy-workbench-gui.exe').write_bytes(b'incomplete setup')
            copy = self.point.with_suffix('') / 'proxy-workbench-gui.exe'
            self.run = self.enterContext(windows._windows(copy))
            password = installed.windows.Installer.password
        self.files = recovery._open(self.point.read_bytes(), password,
                                    (self.home / updates.PUBLIC_KEY).read_text().strip())[0]
        self.server = self.enterContext(closing(ServerFixture(self.home)))
        layout = desktop.Layout(self.home, self.home, self.home, 'per-user', self.home, '')
        with patch.object(desktop, 'journal'), patch.object(desktop, 'network_fingerprint', return_value=[]), \
                patch.object(desktop, 'sys', platform=platform), patch.object(desktop, 'frozen', return_value=True), \
                patch.object(desktop, 'macos_bundle', return_value=self.home / 'Proxy Workbench.app'):
            host = desktop.DesktopHost(layout, platform=platform, tray=False)
            host.adopt(self.server.server)
            state = self.status()
        self.assertEqual(state['code'], 'previous')
        self.assertNotIn('restore_state', state)
        self.assertEqual(self.run.call_count, 2)
        self.run.reset_mock()
        self.request = dict(action='catalog-restore', confirm=True, restore_token=state['restore_token'],
                            point_id=self.point.stem.split('-')[-1], sha256=digest, passphrase=password)
        self.before = desktop.sha256_file(self.home / db.DB_FILENAME)

    def status(self):
        catalog = self.server.app.version_notice.catalog
        with catalog._condition:
            self.assertTrue(catalog._condition.wait_for(lambda: not catalog.status()['checking'], timeout=5))
        return self.server.client.get(previous.ROUTE).json()['catalog']['installation']

    def retry(self, expected, **options):
        response = self.server.client.post(previous.ROUTE, json=dict(self.request, **options))
        self.assertEqual(response.status_code, 200)
        state = self.status()
        self.assertEqual(state['restore_state'], expected)
        self.run.assert_not_called()
        self.assertEqual(desktop.sha256_file(self.home / db.DB_FILENAME), self.before)
        self.assertEqual((self.home / 'gui-settings.json').read_text(), '{"language":"ru"}')
        if expected == 'failed':
            self.assertNotEqual(state['restore_token'], self.request['restore_token'])
            self.request['restore_token'] = state['restore_token']
            return
        output, = self.root.glob('recovered-*')
        self.assertEqual(output.name, state['folder'])
        self.assertFalse(list(self.root.glob('.pwb-recovery-*')))
        self.assertEqual({p.name: p.read_bytes() for p in output.iterdir()}, self.files)
        return output

    def partial(self, platform):
        self.restart(platform, 'partial')
        stage, = self.root.glob('.pwb-recovery-*')
        db_file = stage / db.DB_FILENAME
        inode = db_file.stat().st_ino
        self.assertEqual(db_file.read_bytes(), self.files[db.DB_FILENAME][:41])
        self.retry('failed', passphrase='wrong example password')
        other = self.root / 'linked'
        os.link(db_file, other)
        self.retry('failed')
        self.assertEqual(other.read_bytes(), self.files[db.DB_FILENAME][:41])
        other.unlink()
        self.assertEqual((self.retry('done') / db.DB_FILENAME).stat().st_ino, inode)

    @unittest.skipIf(os.name == 'nt', 'POSIX disk image staging')
    def test_partial_mac_copy(self):
        self.partial('darwin')

    def test_partial_windows_copy_from_previous_gui(self):
        self.partial('win32')

    @unittest.skipIf(os.name == 'nt', 'POSIX disk image staging')
    def test_mac_lost_response_checks_existing_output(self):
        self.restart('darwin', 'published')
        output, = self.root.glob('recovered-*')
        settings = output / 'gui-settings.json'
        settings.write_bytes(b'{}')
        self.retry('failed')
        self.assertEqual(settings.read_bytes(), b'{}')
        settings.write_bytes(self.files[settings.name])
        stamp = check._stamp(settings)
        self.assertEqual(self.retry('done'), output)
        self.assertEqual(check._stamp(settings), stamp)
