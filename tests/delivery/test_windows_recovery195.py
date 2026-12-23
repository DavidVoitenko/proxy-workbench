"""Crash a disposable restore process. Use inert PE files and simulated Windows probes."""
import json
import os
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import desktop as updates
from proxy_workbench.desktop.updates import desktop_receipt as receipt
from proxy_workbench.desktop.updates import desktop_windows as win
from proxy_workbench.delivery import update_preflight as check
from proxy_workbench.delivery import update_preflight_recovery as recovery
from tests.delivery.test_sign_update import pe
from tests.delivery.test_update_preflight import SignedFixture

_CERT = 'AB' * 32
_CODE = '0123456789abcdef'
_PASSWORD = 'temporary synthetic phrase'


@contextmanager
def _windows(data, *, publisher=_CERT, status=0):
    host = data.parent / 'proxy-workbench-gui.exe'
    system = PureWindowsPath(r'C:\Windows\System32')
    machine = SimpleNamespace(platform='win32', executable=str(host))

    def probe(argv, *, env, **kwargs):
        if '-Command' not in argv:
            assert argv[1:] == ['verify', '/pa', str(host)]
            return subprocess.CompletedProcess(argv, 0)
        assert not env['PWB_SETUP']
        assert env['PWB_APP_SHA256'] == desktop.sha256_file(host).upper()
        assert env['PWB_PID'] == str(os.getpid())
        assert '$sha.ComputeHash($app)' in argv[-1] and '$appHash -cne $env:PWB_APP_SHA256' in argv[-1]
        return subprocess.CompletedProcess(argv, status, publisher.encode('ascii') + b'\r\n', b'')

    with patch.object(win, 'sys', machine), patch.object(check, 'sys', machine), \
            patch.object(check, '_windows_x64_available', return_value=True), \
                patch.object(check.platform, 'machine', return_value='AMD64'), \
            patch.object(desktop, 'frozen', return_value=True), patch.object(win, 'run', side_effect=probe) as run, \
            patch.object(win, '_tools', return_value=(system, system / 'signtool.exe')):
        yield run


def _crash(home, phase):
    data = Path(home)
    with _windows(data):
        result, restore = receipt.inspect(data)
        assert result['code'] == 'previous'
        write = recovery.transfer._write_exclusive

        def partial(fd, directory, name, content, created):
            if name == db.DB_FILENAME:
                write(fd, directory, name, content[:37], created)
                os._exit(73)
            write(fd, directory, name, content, created)

        if phase == 'partial':
            recovery.transfer._write_exclusive = partial
        elif phase == 'marker':
            recovery._publish = lambda *a, **kw: os._exit(73)
        elif phase == 'published':
            recovery.file_vault._sync_directory = lambda path: os._exit(73)
        restore(_CODE, _PASSWORD, lambda: None)


class WindowsRecovery(SignedFixture):
    def setUp(self):
        super().setUp()
        self.data = self.data.resolve()
        self.home = self.data.parent
        self.host = self.home / 'proxy-workbench-gui.exe'
        self.host.write_bytes(pe() + b'gui')
        self.version = self.fields['version']
        name = f'proxy-workbench-{self.version}-windows-x64-setup.exe'
        self.fields.update(url=self.fields['url'].rsplit('/', 1)[0] + '/' + name, size=len(pe()))
        self.setup = self.home / name
        self.setup.write_bytes(pe())
        pointer = self.sign(sha256=desktop.sha256_file(self.setup))
        self.files = {db.DB_FILENAME: recovery._snapshot(self.database.resolve(), db.SCHEMA_VERSION),
                      'gui-settings.json': b'{"language":"ru"}'}
        self.point = self.home / f'pre-update-{receipt.PRODUCT_VERSION}-{_CODE}.pwr'
        self.point.write_bytes(recovery._seal(self.files, pointer, _PASSWORD))
        self.point.chmod(0o600)
        self.digest = desktop.sha256_file(self.point)
        (self.data / updates.PUBLIC_KEY).write_text(self.key)
        self.path, _ = receipt.save(self.data, receipt.prepare(self.data), pointer, _CERT.lower(),
                                    self.digest, lambda: None)
        self.marker = self.path.parent / ('restore-' + self.digest)
        self.setup.rename(self.home / 'unused')
        self.setup.write_bytes(b'damaged')
        self.probes = self.enterContext(_windows(self.data))
        self.addCleanup(self.unchanged, desktop.sha256_file(self.database))

    def unchanged(self, original):
        self.assertEqual(desktop.sha256_file(self.database), original)
        self.assertEqual(desktop.sha256_file(self.point), self.digest)
        self.assertEqual(self.setup.read_bytes(), b'damaged')

    def crash(self, phase):
        command = [sys.executable, '-B', '-c', ('from tests.delivery.test_windows_recovery195 import _crash; '
                   'import sys; _crash(*sys.argv[1:])'), self.data, phase]
        result = subprocess.run(command, cwd=Path(__file__).resolve().parents[2], capture_output=True, timeout=30, check=False)
        self.assertEqual(result.returncode, 73, result.stderr)
        self.assertEqual(result.stdout, b'')
        self.assertRegex(self.marker.read_text(), '^[0-9a-f]{80}$')

    def wait(self):
        condition = self.service.catalog._condition
        with condition:
            self.assertTrue(condition.wait_for(lambda: not self.service.catalog.status()['checking'], timeout=5))
        return self.service.status()['catalog']['installation']

    def start(self):
        self.service = updates.DesktopUpdates(self.data)
        self.addCleanup(self.service.close)
        host = SimpleNamespace(app=SimpleNamespace(version_notice=self.service), _quitting=False,
                               server=SimpleNamespace(server_address=('127.0.0.1', 12345)))
        self.service.catalog.bind_installer(host)
        result = self.wait()
        self.assertEqual(result['code'], 'previous')
        self.assertNotIn('restore_state', result)
        self.probes.reset_mock()
        self.request = {'action': 'catalog-restore', 'confirm': True, 'point_id': _CODE, 'sha256': self.digest,
                        'restore_token': result['restore_token'], 'passphrase': _PASSWORD}

    def restore(self, expected, **options):
        self.service.action(dict(self.request, **options))
        result = self.wait()
        self.probes.assert_not_called()
        self.assertEqual(result['restore_state'], expected)
        if expected == 'failed':
            self.request['restore_token'] = result['restore_token']
        else:
            folder = self.home / result['folder']
            self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, self.files)
            self.assertFalse(list(self.home.glob('.pwb-recovery-*')))
            self.assertEqual(list(self.home.glob('recovered-*')), [folder])

    def test_partial_database_requires_fresh_consent_and_matching_prefix(self):
        self.crash('partial')
        stage, = self.home.glob('.pwb-recovery-*')
        prefix = stage / db.DB_FILENAME
        self.assertEqual(prefix.read_bytes(), self.files[db.DB_FILENAME][:37])
        inode = prefix.stat().st_ino
        self.start()
        self.restore('failed', passphrase='wrong temporary secret')
        self.assertEqual(prefix.stat().st_size, 37)
        prefix.write_bytes(b'wrong')
        self.restore('failed')
        self.assertEqual(prefix.read_bytes(), b'wrong')
        prefix.write_bytes(self.files[db.DB_FILENAME][:37])
        self.restore('done')
        self.assertEqual(next(self.home.glob('recovered-*/' + db.DB_FILENAME)).stat().st_ino, inode)

    def test_published_copy_is_checked_without_rewriting(self):
        self.crash('published')
        folder, = self.home.glob('recovered-*')
        modified = folder / 'gui-settings.json'
        modified.write_bytes(b'{}')
        self.start()
        self.restore('failed')
        self.assertEqual(modified.read_bytes(), b'{}')
        modified.write_bytes(self.files[modified.name])
        stamp = check._stamp(modified)
        self.restore('done')
        self.assertEqual(check._stamp(modified), stamp)

    def test_exit_before_staging_and_invalid_marker(self):
        self.crash('marker')
        self.start()
        raw = self.marker.read_bytes()
        self.marker.write_bytes(b'../outside')
        self.restore('failed')
        self.marker.write_bytes((b'0' if raw[:1] != b'0' else b'1') + raw[1:])
        self.restore('failed')
        self.marker.write_bytes(raw)
        self.restore('done')

    def test_same_version_different_signed_setup_is_refused(self):
        saved = json.loads(self.path.read_bytes())
        saved['pointer'] = self.sign(sha256='0' * 64)
        self.path.write_text(json.dumps(saved))
        self.start()
        self.restore('failed')
        self.assertFalse(self.marker.exists())

    def test_gui_bytes_rechecked_with_stale_file_metadata(self):
        self.start()
        original = check._stamp(self.host)
        self.host.write_bytes(pe() + b'XXX')
        stamp = check._file_stamp
        with patch.object(check, '_file_stamp', side_effect=lambda i: original if i.st_ino == original[1] else stamp(i)):
            self.restore('failed')
        self.assertFalse(self.marker.exists())

    def test_receipt_edited_during_probe_with_unchanged_timestamps(self):
        stamp = check._file_stamp
        original = check._stamp(self.path)
        probe = self.probes.side_effect

        def edit(*args, **kwargs):
            result = probe(*args, **kwargs)
            self.path.write_bytes(self.path.read_bytes().replace(_CERT.lower().encode(), b'c' * 64))
            return result

        self.probes.side_effect = edit
        with (patch.object(check, '_file_stamp', side_effect=lambda i: original if i.st_ino == original[1] else stamp(i)),
              self.assertRaisesRegex(check.Refusal, 'changed_during_check')):
            receipt.inspect(self.data)
        self.probes.assert_called_once()

    def test_approval_is_independent_of_old_setup_and_bound_to_live_gui(self):
        with patch.object(receipt, 'PRODUCT_VERSION', self.version):
            result, restore = receipt.inspect(self.data)
            self.assertEqual(result['code'], 'installed')
            self.assertIsNone(restore)
        for kwargs, expected in (({'status': 10}, 'unverified'), ({'publisher': 'CD' * 32}, 'publisher_mismatch')):
            with _windows(self.data, **kwargs):
                result, restore = receipt.inspect(self.data)
                self.assertEqual(result['code'], expected)
                self.assertIsNone(restore)
                self.assertNotIn('restore_token', result)
