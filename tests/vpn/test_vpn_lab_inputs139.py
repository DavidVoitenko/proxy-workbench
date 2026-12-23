"""Private, synthetic boot bundles. No executable, socket or guest is launched."""
import ast
import gzip
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn import lab_inputs as lab
from tests.support.offline_guard import offline_network


FIXTURE = {'Image': b'synthetic kernel', 'IsolatedLinux': b'local test fixture',
           'tests.cpio.gz': gzip.compress(b'private fixture', mtime=0), 'nonce': b'ab' * 16}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class LabPin(unittest.TestCase):
    def test_build_and_installed_reader_pin_the_same_kernel(self):
        path = Path(__file__).resolve().parents[2] / 'packaging/vm_lab/prepare.py'
        tree = ast.parse(path.read_text(encoding='utf-8'))
        pins, = [ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                 and getattr(node.targets[0], 'id', None) == 'PINS']
        self.assertEqual(lab.IMAGE_SHA256, pins['Image'])


@unittest.skipUnless(os.name == 'posix', 'private POSIX inputs')
class LabInputs(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.guest = self.home / 'guest'
        self.guest.mkdir(mode=0o700)
        self.manifest = self.guest / 'manifest.json'
        for name, body in FIXTURE.items():
            dest = self.guest / name
            dest.write_bytes(body)
            dest.chmod(0o700 if name == 'IsolatedLinux' else 0o600)
        self.enterContext(patch.object(lab, 'IMAGE_SHA256', digest(FIXTURE['Image'])))

    def rejected(self, *args):
        with self.assertRaisesRegex(ValueError, '^invalid_lab_inputs$'):
            (lab.create if len(args) == 1 else lab.verify)(*args)

    def test_roundtrip_digest_privacy_and_no_overwrite(self):
        with patch('subprocess.Popen', side_effect=AssertionError('unexpected process')):
            pin = lab.create(self.guest)
            raw = self.manifest.read_bytes()
            self.assertEqual(pin, digest(raw))
            self.assertEqual(stat.S_IMODE(self.manifest.stat().st_mode), 0o600)
            self.assertEqual(set(json.loads(raw)['files']), set(FIXTURE))
            self.assertNotIn(FIXTURE['nonce'], raw)
            self.assertNotIn(bytes(self.guest), raw)
            self.assertEqual(lab.verify(str(self.guest), pin), FIXTURE['nonce'].decode('ascii'))
            self.rejected(self.guest)
            self.assertEqual(self.manifest.read_bytes(), raw)

    def test_changed_files_even_with_matching_size_and_wrong_manifest_authority(self):
        pin = lab.create(self.guest)
        for name, raw in FIXTURE.items():
            file = self.guest / name
            file.write_bytes(raw[:-1] + b'c')
            self.rejected(self.guest, pin)
            file.write_bytes(raw)
        for bad in (pin.upper(), '0' * 64, pin + '\n', None, b'a' * 64):
            self.rejected(self.guest, bad)
        corrupted = json.loads(self.manifest.read_bytes())
        corrupted['files']['../outside'] = corrupted['files'].pop('nonce')
        self.manifest.write_text(json.dumps(corrupted))
        self.rejected(self.guest, pin)
        self.rejected(self.guest, digest(self.manifest.read_bytes()))

    def test_disallow_links_in_directory_inputs_and_manifest(self):
        alias = self.home / 'alias'
        alias.symlink_to(self.guest, target_is_directory=True)
        self.rejected(alias)
        parent_link = self.home / 'parent-link'
        parent_link.symlink_to(self.home, target_is_directory=True)
        self.rejected(parent_link / 'guest')
        file = self.guest / 'nonce'
        original = self.home / 'outside'
        file.rename(original)
        file.symlink_to(original)
        self.rejected(self.guest)
        file.unlink()
        os.link(original, file)
        self.rejected(self.guest)
        original.unlink()
        pin = lab.create(self.guest)
        self.manifest.rename(original)
        self.manifest.symlink_to(original)
        self.rejected(self.guest, pin)
        self.rejected(self.guest)

    def test_permissions_wrong_owner_nonlocal_and_special_files(self):
        self.guest.chmod(0o755)
        self.rejected(self.guest)
        self.guest.chmod(0o700)
        with patch.object(lab, '_local_volume', return_value=False):
            self.rejected(self.guest)
        with patch.object(lab.os, 'geteuid', return_value=os.geteuid() + 1):
            self.rejected(self.guest)
        for name, bad in [('Image', 0o644), ('nonce', 0o660), ('IsolatedLinux', 0o600), ('IsolatedLinux', 0o4700)]:
            file = self.guest / name
            file.chmod(bad)
            self.rejected(self.guest)
            file.chmod(0o700 if name == 'IsolatedLinux' else 0o600)
        file = self.guest / 'nonce'
        file.unlink()
        os.mkfifo(file, 0o600)
        self.rejected(self.guest)
        self.assertFalse(self.manifest.exists())

    def test_format_size_and_kernel_pin(self):
        for name, invalid in [('nonce', b'0' * 31), ('nonce', b'f' * 32 + b'\n'), ('nonce', b'A' * 32),
                              ('nonce', b'g' * 32), ('tests.cpio.gz', b'not gzip'), ('Image', b'wrong'),
                              ('IsolatedLinux', b'')]:
            file = self.guest / name
            file.write_bytes(invalid)
            self.rejected(self.guest)
            file.write_bytes(FIXTURE[name])
        with (self.guest / 'IsolatedLinux').open('wb') as stream:
            stream.truncate((16 << 20) + 1)
        self.rejected(self.guest)
        self.assertFalse(self.manifest.exists())

    def test_rename_of_already_hashed_file_is_detected_before_return(self):
        pin = lab.create(self.guest)
        read = lab._read

        def race(folder, entries, name, limit):
            if name == 'nonce':
                file = self.guest / 'Image'
                file.rename(self.home / 'previous')
                file.write_bytes(FIXTURE['Image'])
                file.chmod(0o600)
            return read(folder, entries, name, limit)

        with patch.object(lab, '_read', race):
            self.rejected(self.guest, pin)
