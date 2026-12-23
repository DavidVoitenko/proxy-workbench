"""Portable FAT32 acceptance. See docs/program/portable.md for the two-guest setup."""
import errno
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


GUEST = sys.platform == 'linux' and os.getenv('PWB_TEST_FAT216') == '1'
if GUEST:
    # The isolated guest has only these two probes, no installed Workbench.
    sys.path.append(str(Path(__file__).resolve().parents[1]))
    from tests.project import test_portable215 as usb
else:
    from tests.project import test_portable215 as usb


@unittest.skipUnless(GUEST, 'requires the isolated FAT32 USB lab')
class FatTransfer(usb.PortableUSB):
    def test_move(self):
        mount = Path(os.environ['PWB_TEST_MOUNT215'])
        self.assertEqual(Path('/sys/block/sda/removable').read_text().strip(), '1')
        self.assertIn(' - vfat /dev/sda ', Path('/proc/self/mountinfo').read_text())
        self.assertEqual(mount.stat().st_uid, os.geteuid())
        if os.getenv('PWB_TEST_FAT_REFUSAL'):
            self.check_refusal(mount)
            return
        self.assertEqual(stat.S_IMODE(mount.stat().st_mode), 0o700)
        super().test_move()
        vault = Path(str(self.image) + '.profile/data/personal.pwv')
        self.assertTrue(vault.read_bytes().startswith(b'PWBVAULT\x01'))
        self.assertFalse(vault.stat().st_mode & 0o077)
        self.assertFalse(list(vault.parent.glob('.pwb-sealed-*')))

    def check_refusal(self, mount):
        self.assertNotEqual(os.geteuid(), 0)
        self.assertEqual(os.listdir('/sys/class/net'), ['lo'])
        self.assertEqual(mount.stat().st_dev, Path('/dev/sda').stat().st_rdev)
        image = mount / 'Kit/Proxy Workbench.AppImage'
        data = Path(str(image) + '.profile/data')
        self.assertEqual(hashlib.sha256(image.read_bytes()).hexdigest(), os.environ['PWB_TEST_IMAGE_SHA256'])

        def hashes():
            return {p.name: hashlib.sha256(p.read_bytes()).digest() for p in data.iterdir() if p.is_file()}

        before = hashes()
        self.assertTrue({'personal.pwv', 'proxies.sqlite3'} <= before.keys())
        result = subprocess.run([image, '--print-paths'], capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(result.stdout)
        expected = b'0700' if mount.stat().st_mode & 0o077 else b'Profile files must be private'
        self.assertIn(expected, result.stderr)
        self.assertEqual(hashes(), before)
        print('UNSAFE_MASK_REFUSED', os.getenv('PWB_TEST_FAT_REFUSAL'))

    def request(self, route, **payload):
        if route == 'api/session':
            lock = Path(str(self.image) + '.profile/data/desktop-instance.lock')
            address = json.loads(lock.read_bytes())['control']
            self.assertTrue(address.startswith('unix:///tmp/pw-control-'))
            self.socket = Path(address.removeprefix('unix://'))
            self.assertTrue(self.socket.is_socket())
            self.assertEqual(stat.S_IMODE(self.socket.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(self.socket.parent.stat().st_mode), 0o700)
            self.assertEqual(self.socket.parent.stat().st_uid, os.geteuid())
        return super().request(route, **payload)

    def desktop(self, *args, **kwargs):
        super().desktop(*args, **kwargs)
        self.assertFalse(self.socket.parent.exists())
        print('PRIVATE_SOCKET_CLEAN')


@unittest.skipIf(GUEST or os.name != 'posix', 'source checkout on POSIX only')
class ExclusiveVault(unittest.TestCase):
    def test_creation_never_replaces_an_existing_file(self):
        from proxy_workbench.base import file_vault
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / file_vault.FILENAME
            stage = Path(folder) / 'new'
            target.write_bytes(b'existing')
            stage.write_bytes(b'encrypted')
            with self.assertRaises(FileExistsError):
                file_vault._publish_new(stage, target, stage.stat(), target.parent.stat())
            self.assertEqual(target.read_bytes(), b'existing')

    def test_no_link_fallback_rejects_races(self):
        from proxy_workbench.desktop import host as desktop
        from proxy_workbench.base import file_vault
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / 'data'
            data.mkdir(mode=0o700)
            target = data / file_vault.FILENAME
            stage = data / 'new'
            stage.write_bytes(b'encrypted')
            stage.chmod(0o600)
            target.symlink_to(data / 'absent')
            with (patch.object(file_vault, 'sys', SimpleNamespace(platform='linux')),
                  patch.object(desktop, '_portable_session', SimpleNamespace(data=data)),
                  patch.object(os, 'link', side_effect=OSError(errno.EPERM, 'no links'))):
                with self.assertRaises(FileExistsError):
                    file_vault._publish_new(stage, target, stage.stat(), data.stat())
                self.assertTrue(target.is_symlink())
                target.unlink()
                before = data.stat()
                data.rename(data.with_name('before'))
                data.mkdir(mode=0o700)
                (data.with_name('before') / 'new').rename(stage)
                with self.assertRaisesRegex(file_vault.VaultError, 'vault_changed'):
                    file_vault._publish_new(stage, target, stage.stat(), before)
                self.assertFalse(target.exists())

    def test_refuse_an_unrelated_profile_without_hard_links(self):
        from proxy_workbench.base import file_vault
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / file_vault.FILENAME
            stage = Path(folder) / 'new'
            stage.write_bytes(b'encrypted')
            with patch.object(os, 'link', side_effect=OSError(errno.EPERM, 'no links')):
                with self.assertRaises(PermissionError):
                    file_vault._publish_new(stage, target, stage.stat(), target.parent.stat())
            self.assertFalse(target.exists())


if __name__ == '__main__':
    unittest.main()
