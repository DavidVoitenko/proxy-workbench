"""Refuse modified and untrusted guest inputs before assembling a test image."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'packaging'), *sys.path]):
    from vm_lab import prepare


class GuestPreparation(unittest.TestCase):
    def test_digest_mismatch_and_symlink_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / 'boot'
            p.write_bytes(b'local sample')
            correct = hashlib.sha256(p.read_bytes()).hexdigest()
            self.assertEqual(prepare.local(p, correct), b'local sample')
            alias = p.with_name('alias')
            try:
                alias.symlink_to(p)
            except (OSError, NotImplementedError):
                pass
            else:
                with self.assertRaises(ValueError):
                    prepare.local(alias, correct)
            p.write_bytes(b'modified')
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                prepare.local(p, correct)

    def test_no_overlay_created_for_bad_boot_file(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            (folder / 'vmlinuz-virt').write_bytes(b'bad image')
            with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                prepare.prepare(folder, folder / 'archive', folder)
            self.assertEqual(list(folder.glob('guest-*')), [])
