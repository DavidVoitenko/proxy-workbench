"""Synthetic APK-shaped data only. No Android code, network or installation."""
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.vpn.devices import mobile_kit as mobile
from tests.support.offline_guard import offline_network


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def fixture(xml=None, extra=None):
    target = io.BytesIO()
    with zipfile.ZipFile(target, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        # Minimal binary XML envelope with an empty string pool, no executable code.
        if xml is not False:
            archive.writestr('AndroidManifest.xml', xml or struct.pack('<HHIHHIIIIII', 3, 8, 36, 1, 28,
                                                                       28, 0, 0, 0, 28, 0))
        archive.writestr(extra or 'assets/demo.txt', b'not executable')
    return target.getvalue()


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'requires private Windows mkdir support')
class MobileKitTests(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.enterContext(patch('subprocess.Popen', side_effect=AssertionError('unexpected process')))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='PRIVATE '))).resolve()
        self.target = self.home / 'transfer'
        self.apk = self.home / 'PRIVATE-file.apk'
        self.apk.write_bytes(fixture())
        self.digest = sha(self.apk.read_bytes())
        self.license = self.home / 'PRIVATE-license.txt'
        self.license.write_text('Synthetic public license for this test.\n')
        self.url = 'https://example.invalid/client/source/v2.0'
        self.public = self.home / 'trusted.pub'
        self.sig = self.home / 'proof.sig'
        key = Ed25519PrivateKey.generate()
        self.public.write_text(key.public_key().public_bytes_raw().hex())
        self.seed = key.private_bytes_raw().hex()

    def cli(self, action, *options, code='ok', folder=None, digest=None):
        args = [action, '--kit', str(folder or self.target), '--apk-sha256', digest or self.digest, *map(str, options)]
        stdin = io.TextIOWrapper(io.BytesIO((self.seed + '\n').encode()))
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, 'stdin', stdin), redirect_stdout(out), redirect_stderr(err):
            status = mobile.main(args)
        result = json.loads(out.getvalue())
        self.assertEqual(err.getvalue(), '')
        self.assertEqual(result['code'], code)
        self.assertEqual(result['ok'], code == 'ok')
        self.assertEqual(status, int(code != 'ok'))
        for marker in ('PRIVATE', str(self.home), self.seed, self.public.read_text()):
            self.assertNotIn(marker, out.getvalue())
        return result

    def create(self, code='ok', confirm=True, source=None, digest=None):
        return self.cli('create', '--apk', self.apk, '--name', 'Тестовый клиент', '--version', '2.0-beta.1',
                        '--source-url', source or self.url, '--license', 'LicenseRef-Example',
                        '--license-file', self.license, *(['--confirm-redistribution'] if confirm else []),
                        code=code, digest=digest)

    def test_move_and_check_inventory(self):
        receipt = self.create()
        self.assertEqual({p.name for p in self.target.iterdir()},
                         {'MOBILE-KIT.json', 'LICENSE.txt', 'READ-ME.txt', 'client.apk'})
        self.assertEqual((self.target / mobile.APK).read_bytes(), self.apk.read_bytes())
        self.assertEqual((self.target / mobile.LICENSE).read_bytes(), self.license.read_bytes())
        manifest = (self.target / mobile.MANIFEST).read_bytes()
        self.assertEqual(sha(manifest), receipt['manifest_sha256'])
        self.assertNotIn(b'PRIVATE', manifest)
        self.assertTrue(json.loads(manifest)['redistribution_confirmed'])
        guide = (self.target / mobile.GUIDE).read_text()
        self.assertIn(self.url, guide)
        self.assertIn('Тестовый клиент', guide)
        self.assertIn('LicenseRef-Example', guide)
        self.assertFalse(receipt['apk_certificate_verified'])
        self.create(code='kit_exists')
        relocated = self.home / 'other machine'
        shutil.copytree(self.target, relocated)
        self.apk.unlink()
        self.license.unlink()
        self.assertEqual(self.cli('verify', '--manifest-sha256', sha(manifest), folder=relocated), receipt)
        self.cli('verify', code='trust_anchor_required')
        self.cli('verify', '--manifest-sha256', '0' * 64, code='manifest_mismatch')

    def test_refuse_before_publication(self):
        self.create(code='redistribution_confirmation_required', confirm=False)
        self.create(code='apk_mismatch', digest='0' * 64)
        self.create(code='trusted_sha256_required', digest='missing')
        for link in ('http://example.invalid/source', 'https://example.invalid/path?query',
                     'https://example.invalid/path#fragment', 'https://example.invalid/../source'):
            self.create(code='invalid_source_url', source=link)
        self.license.write_bytes(b'\x00')
        self.create(code='invalid_license')
        self.assertFalse(self.target.exists())

    def test_rejects_non_apk_and_unsafe_members_even_if_hash_matches(self):
        for raw in (b'not an APK', fixture(False), fixture(b'not binary XML'), fixture(extra='../outside')):
            self.apk.write_bytes(raw)
            self.create(code='invalid_apk', digest=sha(raw))
        self.assertFalse(self.target.exists())
        self.assertFalse((self.home / 'outside').exists())

    def test_rejects_changes_to_every_member(self):
        digest = self.create()['manifest_sha256']
        for filename, code in ((mobile.APK, 'apk_mismatch'), (mobile.MANIFEST, 'manifest_mismatch'),
                               (mobile.LICENSE, 'manifest_mismatch'), (mobile.GUIDE, 'guide_mismatch')):
            with self.subTest(filename=filename):
                path = self.target / filename
                original = path.read_bytes()
                path.write_bytes(original + b'!')
                self.cli('verify', '--manifest-sha256', digest, code=code)
                path.unlink()
                self.cli('verify', '--manifest-sha256', digest, code='missing_file')
                path.write_bytes(original)
        (self.target / 'other').touch()
        self.cli('verify', '--manifest-sha256', digest, code='unexpected_file')

    def test_detached_proof_and_replaced_labels(self):
        digest = self.create()['manifest_sha256']
        pair = ('--signature', self.sig, '--public-key-file', self.public)
        sign = ('--manifest-sha256', digest, '--key-stdin', *pair)
        self.cli('sign', *sign)
        self.cli('sign', *sign, code='signature_exists')
        self.assertTrue(self.cli('verify', *pair)['signature_verified'])
        self.assertEqual(self.sig.stat().st_size, 64)
        self.cli('verify', *pair, digest='0' * 64, code='apk_mismatch')
        another = self.home / 'new'
        self.cli('create', '--apk', self.apk, '--name', 'Another', '--version', '2.1', '--license', 'Example',
                 '--source-url', self.url, '--license-file', self.license, '--confirm-redistribution', folder=another)
        self.cli('verify', *pair, folder=another, code='invalid_signature')
        self.sig.write_bytes(b'x' * 64)
        self.cli('verify', *pair, code='invalid_signature')

    @unittest.skipUnless(os.name == 'posix', 'requires file links')
    def test_no_links_and_no_internal_signature(self):
        alias = self.home / 'alias'
        alias.symlink_to(self.apk)
        original = self.license
        self.license = alias
        self.create(code='unsafe_path')
        self.license = original
        digest = self.create()['manifest_sha256']
        self.cli('sign', '--key-stdin', '--manifest-sha256', digest, '--public-key-file', self.public,
                 '--signature', self.target / 'proof', code='external_file_required')
        path = self.target / mobile.APK
        path.unlink()
        os.link(self.apk, path)
        self.cli('verify', '--manifest-sha256', digest, code='unsafe_path')

    def test_source_changed_during_copy_leaves_no_folder(self):
        copy = mobile.delivery._stream_copy_new

        def replace(*args):
            self.apk.write_bytes(b'changed')
            copy(*args)

        with patch.object(mobile.delivery, '_stream_copy_new', side_effect=replace):
            self.create(code='changed_file')
        self.assertFalse(self.target.exists())
        self.assertFalse(list(self.home.glob('.pwb-kit-*')))
