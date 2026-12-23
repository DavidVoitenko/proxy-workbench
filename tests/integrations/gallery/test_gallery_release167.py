"""Offline publication from a local community gallery with a synthetic signing key."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.integrations.gallery import (
    bundle as gallery_bundle, profiles as profile_gallery, signed as signed_gallery,
)
from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[3]


class GalleryRelease(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(attempts.collect_children)
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.gallery = self.tmp / 'community gallery'
        self.gallery.mkdir()
        for name in ('demo-status-page.json', 'demo-public-api.json'):
            shutil.copyfile(ROOT / 'examples/gallery' / name, self.gallery / name)
        self.entry = self.gallery / 'demo-status-page.json'
        self.output = self.tmp / 'release.json'
        self.public = self.tmp / 'publisher.pub'
        self.key = Ed25519PrivateKey.generate()
        self.private = self.key.private_bytes_raw().hex().encode('ascii')
        self.public.write_text(self.key.public_key().public_bytes_raw().hex(), encoding='ascii')
        now = int(time.time())
        self.trust = ['--publisher', 'example', '--public-key-file', str(self.public)]
        self.meta = [*self.trust, '--revision', '7', '--issued-at', str(now - 60),
                     '--expires-at', str(now + 3600), '--output', str(self.output)]
        self.args = ['sign', '--gallery', str(self.gallery), *self.meta]

    def cli(self, *args, status=0, key=b''):
        run = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.gallery_bundle', *args],
                             input=key, cwd=ROOT, capture_output=True)
        self.assertNotIn(self.private, run.stdout + run.stderr)
        self.assertEqual(run.returncode, status, (run.stdout, run.stderr))
        self.assertEqual(run.stderr, b'')
        result = json.loads(run.stdout)
        self.assertEqual(result['ok'], status == 0)
        return result

    def reject(self, args):
        # Denials before signing must never request the key.
        output = io.StringIO()
        with patch.object(signed_gallery, 'sign_from_stdin', side_effect=AssertionError), \
                contextlib.redirect_stdout(output):
            self.assertEqual(gallery_bundle.main(args), 2)
        self.assertFalse(self.output.exists())
        return json.loads(output.getvalue())['code']

    def test_preview_sign_verify_and_refuse_overwrite(self):
        plan = self.cli(*self.args)
        self.assertFalse(plan['signed'])
        self.assertFalse(self.output.exists())
        files = sorted(self.gallery.iterdir())
        self.assertEqual(plan['files'], [
            {'file': path.name, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()} for path in files])
        self.assertEqual(plan['entries'], [json.loads(path.read_bytes()) for path in files])
        args = [*self.args, '--confirm-sha256', plan['confirm_sha256'], '--key-stdin']
        result = self.cli(*args, key=self.private)
        raw = self.output.read_bytes()
        self.assertEqual(result['sha256'], hashlib.sha256(raw).hexdigest())
        verified = self.cli('signed-verify', '--bundle', self.output, *self.trust)
        self.assertEqual(verified['entries'], plan['entries'])
        self.assertEqual(verified['key_sha256'], plan['key_sha256'])
        self.assertEqual(verified['revision'], 7)
        self.assertEqual(self.cli(*args, status=2)['code'], 'already_exists')
        self.assertEqual(self.output.read_bytes(), raw)

    def test_approval_binds_metadata_destination_key_and_full_text(self):
        plan = self.cli(*self.args)
        approval = ['--confirm-sha256', plan['confirm_sha256'], '--key-stdin']
        self.assertEqual(self.reject([*self.args, '--key-stdin']), 'confirmation_and_key_required')
        self.assertEqual(self.reject([*self.args, *approval[:-1]]), 'confirmation_and_key_required')
        for original, replacement in [('7', '8'), (str(self.output), str(self.tmp / 'other.json'))]:
            changed = [replacement if x == original else x for x in self.args]
            self.assertEqual(self.reject(changed + approval), 'confirmation_changed')
        original = self.public.read_bytes()
        self.public.write_text(Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex())
        self.assertEqual(self.reject(self.args + approval), 'confirmation_changed')
        self.public.write_bytes(original)
        entry = json.loads(self.entry.read_bytes())
        entry['summary'] = 'Valid wording changed after review'
        self.entry.write_bytes(profile_gallery._dumps(entry).encode())
        denied = self.cli(*self.args, *approval, key=self.private, status=2)
        self.assertEqual(denied['code'], 'confirmation_changed')
        self.assertFalse(self.output.exists())

    def test_change_during_signing_discards_signature(self):
        args = [*self.args, '--confirm-sha256', self.cli(*self.args)['confirm_sha256'], '--key-stdin']

        def sign(message, public):
            self.entry.unlink()
            return self.key.sign(message)

        output = io.StringIO()
        with patch.object(signed_gallery, 'sign_from_stdin', side_effect=sign), contextlib.redirect_stdout(output):
            self.assertEqual(gallery_bundle.main(args), 2)
        self.assertEqual(json.loads(output.getvalue())['code'], 'confirmation_changed')
        self.assertFalse(self.output.exists())

    def test_every_directory_entry_must_be_an_approved_regular_file(self):
        for name in ('.hidden', 'extra.txt', 'extra.py', 'other.json'):
            with self.subTest(name=name):
                other = self.gallery / name
                other.write_bytes(b'{}')
                self.reject(self.args)
                other.unlink()
        child = self.gallery / 'nested.json'
        child.mkdir()
        self.assertEqual(self.reject(self.args), 'invalid_gallery')
        child.rmdir()
        if os.name == 'posix':
            child.symlink_to(self.entry)
            self.assertEqual(self.reject(self.args), 'invalid_gallery')
            child.unlink()
            link = self.tmp / 'outside.json'
            link.hardlink_to(self.entry)
            self.assertEqual(self.reject(self.args), 'invalid_gallery')
            link.unlink()
            self.entry.chmod(0o700)
            self.assertEqual(self.reject(self.args), 'invalid_gallery')
            self.entry.chmod(0o600)
        self.assertEqual(self.reject([*self.args[:-1], str(child)]), 'output_inside_gallery')

    def test_reject_empty_oversized_and_redirected_catalogs(self):
        empty = self.tmp / 'empty'
        empty.mkdir()
        self.assertEqual(self.reject(['sign', '--gallery', str(empty), *self.meta]), 'invalid_gallery')
        if os.name == 'posix':
            alias = self.tmp / 'alias'
            alias.symlink_to(self.gallery, target_is_directory=True)
            self.assertEqual(self.reject(['sign', '--gallery', str(alias), *self.meta]), 'invalid_gallery')
        for index in range(gallery_bundle.MAX_BUNDLE_ENTRIES + 1):
            (empty / f'entry-{index}.json').write_bytes(b'{}')
        self.assertEqual(self.reject(['sign', '--gallery', str(empty), *self.meta]), 'invalid_gallery')
        self.entry.write_bytes(b' ' * (gallery_bundle.MAX_ENTRY_BYTES + 1))
        self.assertEqual(self.reject(self.args), gallery_bundle.E_GALLERY_IO)

    def test_changed_moderation_report_cannot_approve_other_bytes(self):
        run = subprocess.run

        def changed_report(*args, **kwargs):
            self.assertEqual(kwargs['stdin'], subprocess.DEVNULL)
            result = run(*args, **kwargs)
            data = json.loads(result.stdout)
            data['items'][0]['sha256'] = '0' * 64
            result.stdout = json.dumps(data).encode()
            return result

        with patch.object(signed_gallery.subprocess, 'run', side_effect=changed_report):
            self.assertEqual(self.reject(self.args), 'gallery_moderation_failed')

    def test_strict_pr_moderation_and_original_array_mode(self):
        original = self.entry.read_bytes()
        self.entry.write_bytes(original + b' ')
        self.assertEqual(self.reject(self.args), 'gallery_moderation_failed')
        entry = json.loads(original)
        entry['summary'] = 'Read /etc/example first'
        self.entry.write_bytes(profile_gallery._dumps(entry).encode())
        self.assertEqual(self.reject(self.args), 'gallery_moderation_failed')
        array = self.tmp / 'array.json'
        array.write_text(json.dumps([json.loads(original)]))
        args = ['sign', '--bundle', str(array), *self.meta]
        self.assertEqual(self.reject(args), 'invalid_sign_arguments')
        self.assertTrue(self.cli(*args, '--key-stdin', key=self.private)['signed'])
