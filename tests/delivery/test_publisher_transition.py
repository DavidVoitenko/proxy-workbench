"""One release delegated by the installed Desktop key. Only temporary signers."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.delivery import publisher_transition as transition, update_preflight as check
from proxy_workbench.desktop.updates import desktop
from tests.delivery import test_update_catalog154 as prepare
from tests.delivery.test_sign_update import VERSION, dmg, signer
from tests.project.test_live_backup import rotate


class Transition(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.data = self.home / 'data'
        self.folder = self.data / desktop.DIRECTORY
        self.folder.mkdir(parents=True)
        self.old, self.new = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
        self.pin, self.next = (key.public_key().public_bytes_raw() for key in (self.old, self.new))
        self.name = f'proxy-workbench-{VERSION}-macos-arm64.dmg'
        self.enterContext(patch.object(check, '_target', return_value=self.name))
        (self.folder / self.name).write_bytes(dmg())
        self.cert = self.issue()
        self.path = self.folder / desktop.CATALOG

    def issue(self, version=VERSION):
        return rotate.issue(self.pin, self.next, self.old.private_bytes_raw().hex(), version=version, days=1)

    def signed(self, cert):
        entry, _ = signer.describe(self.folder / self.name, min_data_schema=1, max_data_schema=1,
                                   target_data_schema=1, public_key=self.next.hex())
        catalog = dict(format=check.CATALOG, version=VERSION, entries={self.name: entry}, key_id=entry['key_id'])
        if cert is not None:
            catalog['transition'] = cert
        return signer.sign(catalog, self.new.private_bytes_raw().hex(), self.next.hex())

    def test_signing_cli_through_desktop_with_unchanged_builtin_pin_and_detached_receipt(self):
        change = self.home / 'change.json'
        change.write_text(json.dumps(self.cert))
        args = ['--release-dir', str(self.folder), '--public-key', self.next.hex(), '--sign', '--key-stdin',
                '--output', str(self.path), '--transition', str(change), '--min-data-schema', '1',
                '--max-data-schema', '1', '--target-data-schema', '1']
        with patch.object(sys, 'stdin', io.StringIO(self.new.private_bytes_raw().hex())), redirect_stdout(io.StringIO()):
            self.assertEqual(signer.main(args), 0)
        with patch.object(check, '_BUILTIN_PUBLISHER', self.pin):
            result, catalog = desktop._inspect(self.data, check.PRODUCT_VERSION)
            self.assertTrue(result['available'] and result['publisher_verified'])
            pointer = catalog['entries'][self.name]
            self.assertEqual(check._verify_pointer(pointer, None, require_newer=True).version, VERSION)
            self.assertEqual(check._publisher_key(None), self.pin.hex())
            self.assertFalse((self.data / desktop.PUBLIC_KEY).exists())
        with patch.object(check, '_BUILTIN_PUBLISHER', self.next), patch.object(check, 'PRODUCT_VERSION', VERSION), \
                patch.object(transition.time, 'time', return_value=self.cert['expires_at']):
            self.assertEqual(check._verify_pointer(pointer, None, require_newer=False).version, VERSION)

    def test_both_proofs_required_even_when_successor_can_sign_every_entry(self):
        for cert in (None, dict(self.cert, signature='00' * 64), dict(self.cert, issued_at=True),
                     dict(self.cert, expires_at=self.cert['expires_at'] + 1), self.issue(''), self.issue('9.9.9')):
            with self.assertRaises(check.Refusal):
                check._verify_catalog(self.signed(cert), self.pin.hex(), require_newer=False)
        catalog = self.signed(self.cert)
        with self.assertRaises(check.Refusal):
            check._verify_catalog(catalog, Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex(),
                                  require_newer=False)
        with self.assertRaises(check.Refusal):
            check._verify_catalog(dict(catalog, signature='bad'), self.pin.hex(), require_newer=False)
        with self.assertRaises(check.Refusal):
            check._verify_pointer(dict(catalog['entries'][self.name], signature='bad'), self.pin.hex(), require_newer=True)

    def test_ci_requires_independent_previous_fingerprint_before_signing(self):
        ci = prepare.CatalogCI()
        self.addCleanup(ci.doCleanups)
        ci.setUp()
        ci.stage('fetch')
        cert = rotate.issue(self.pin, bytes.fromhex(ci.public), self.old.private_bytes_raw().hex(), version=VERSION)
        with patch.dict(os.environ, UPDATE_TRANSITION=json.dumps(cert), UPDATE_PREVIOUS_SHA256='0' * 64):
            self.assertEqual(ci.stage('sign', failed=True), 0)
            os.environ['UPDATE_PREVIOUS_SHA256'] = hashlib.sha256(self.pin).hexdigest()
            with patch.dict(os.environ, UPDATE_TRANSITION=json.dumps(dict(cert, expires_at=1))):
                self.assertEqual(ci.stage('sign', failed=True), 0)
            ci.stage('sign')
        catalog = json.loads(ci.output.read_bytes())
        self.assertEqual(check._verify_catalog(catalog, self.pin.hex(), require_newer=True).keys(), ci.names)

    def test_clock_and_installed_version_cannot_reopen_a_delegation(self):
        catalog = self.signed(self.cert)
        for when in (self.cert['issued_at'] - 1, self.cert['expires_at']):
            with patch.object(transition.time, 'time', return_value=when), self.assertRaises(check.Refusal):
                check._verify_catalog(catalog, self.pin.hex(), require_newer=False)
        for version in (VERSION, '999.0.0'):
            with patch.object(check, 'PRODUCT_VERSION', version), self.assertRaises(check.Refusal):
                check._verify_catalog(catalog, self.pin.hex(), require_newer=False)
        with patch.object(check, '_BUILTIN_PUBLISHER', self.next), self.assertRaises(check.Refusal):
            check._verify_catalog(catalog, self.pin.hex(), require_newer=False)

    def test_retired_signer_cannot_offer_a_later_version_on_its_own(self):
        entry, _ = signer.describe(self.folder / self.name, min_data_schema=1, max_data_schema=1,
                                   target_data_schema=1, public_key=self.pin.hex())
        fields = dict(format=check.CATALOG, version=VERSION, entries={self.name: entry}, key_id=entry['key_id'])
        catalog = signer.sign(fields, self.old.private_bytes_raw().hex(), self.pin.hex())
        with patch.object(check, '_BUILTIN_PUBLISHER', self.next), self.assertRaisesRegex(
                check.Refusal, 'publisher_key_mismatch'):
            check._verify_catalog(catalog, None, require_newer=True)
