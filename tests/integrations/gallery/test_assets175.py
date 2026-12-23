"""One signed gallery profile, temporary keys, isolated data and no network."""
from contextlib import closing, redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__ as cli
from proxy_workbench.delivery.catalog import releases as catalog
from proxy_workbench.base.storage import db
from proxy_workbench.integrations.gallery import profiles as profile_gallery
from proxy_workbench.proxies.checks import profiles


class SignedProfileTests(unittest.TestCase):
    def setUp(self):
        for call in ('socket.getaddrinfo', 'socket.socket.connect', 'subprocess.Popen'):
            self.enterContext(patch(call, side_effect=AssertionError(call)))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'workbench'
        self.data.mkdir()
        db.migrate(self.data)
        self.release = self.home / 'release'
        self.public = self.home / 'test.pub'
        self.key = Ed25519PrivateKey.generate()
        self.public.write_text(self.key.public_key().public_bytes_raw().hex())
        self.entry = profile_gallery.DEFAULT_GALLERY / 'demo-public-api.json'
        self.geo = self.home / 'geo.json'
        self.geo.write_bytes(b'{"tzdb":"2026a","cldr":"49","regions":{"AA":["aa-AA","Test/Zone"]}}')
        self.pin = self.create()['catalog_sha256']

    def invoke(self, *args):
        buf = io.StringIO()
        seed = self.key.private_bytes_raw().hex()
        stdin = io.TextIOWrapper(io.BytesIO(seed.encode() if args[0] == 'create' else b''))
        with stdin, redirect_stdout(buf), patch.object(sys, 'stdin', stdin):
            rc = cli.main(['asset-catalog', *map(str, args), '--version', '7', '--public-key-file', str(self.public)])
        for marker in (str(self.home), seed, 'example.invalid', 'PRIVATE'):
            self.assertNotIn(marker, buf.getvalue())
        result = json.loads(buf.getvalue())
        self.assertEqual(rc, 0 if result['ok'] else 1)
        return result

    def create(self, profile=True):
        return self.invoke('create', '--output', self.release, '--key-stdin', '--asset', 'geodata', self.geo,
                           *(['--asset', 'profile', self.entry] if profile else []))

    def verify(self, *args, data=None):
        return self.invoke('verify', '--directory', self.release, '--confirm-sha256', self.pin,
                           '--db', data or self.data, *args)

    def saved(self):
        with closing(db.connect(self.data, read_only=True)) as conn:
            return profiles.ProfileStore(conn).list(include_archived=True)

    def test_preview_then_import_and_replay(self):
        plan = self.verify('--preview')
        self.assertEqual(plan['code'], 'profile_planned')
        self.assertFalse(plan['applied'])
        self.assertFalse(self.saved())
        self.assertEqual(plan['profile']['kind'], 'profile')
        self.assertEqual(plan['profile']['entry_class'], 'demo')
        self.assertEqual(plan['profile']['maintainer'], profile_gallery.load_entry(self.entry)['maintainer'])
        self.assertNotEqual(plan['install_sha256'], self.pin)
        self.assertEqual(self.verify('--install-profile', self.pin)['code'], 'install_plan_mismatch')
        args = ('--install-profile', plan['install_sha256'])
        result = self.verify(*args, data=self.data / db.DB_FILENAME)
        self.assertEqual(result['code'], 'profile_installed')
        self.assertTrue(result['applied'])
        for key in ('catalog_sha256', 'install_sha256', 'publisher', 'version', 'expires_at', 'local_revision'):
            self.assertEqual(plan[key], result[key])
        self.assertNotEqual(result['local_revision_after'], plan['local_revision'])
        self.assertEqual(self.verify(*args)['code'], 'profile_conflict')
        saved, = self.saved()
        self.assertEqual((saved.profile_id, saved.revision), (result['profile_id'], result['profile_revision']))
        self.assertEqual(saved.digest, plan['profile']['digest'])
        self.assertFalse(saved.is_default)

    def test_require_exact_action_pin_and_kind(self):
        args = ('verify', '--directory', self.release)
        self.assertNotIn('install_sha256', self.invoke(*args, '--preview'))
        self.assertEqual(self.invoke(*args, '--db', self.data, '--preview')['code'], 'catalog_pin_required')
        self.assertEqual(self.verify()['code'], 'preview_required')
        self.assertEqual(self.verify('--install-profile', 'PRIVATE')['code'], 'invalid_digest')
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.verify('--preview', '--install-profile', self.pin)
        self.release = self.home / 'other'
        self.pin = self.create(profile=False)['catalog_sha256']
        self.assertEqual(self.verify('--preview')['code'], 'profile_unavailable')
        self.assertFalse(self.saved())

    def test_different_database_and_intervening_profile(self):
        sha = self.verify('--preview')['install_sha256']
        other = self.home / 'second'
        db.migrate(other)
        self.assertEqual(self.verify('--install-profile', sha, data=other)['code'], 'install_plan_mismatch')
        with closing(db.connect(self.data)) as conn:
            spec = profile_gallery.validate_entry(profile_gallery.load_entry(self.entry)).spec
            profiles.ProfileStore(conn).create('Intervening', spec)
        self.assertEqual(self.verify('--install-profile', sha)['code'], 'install_plan_mismatch')
        self.assertEqual([p.name for p in self.saved()], ['Intervening'])

    def test_race_after_read_only_precheck(self):
        sha = self.verify('--preview')['install_sha256']
        target = self.data / db.DB_FILENAME
        connect = db.connect
        spec = profile_gallery.validate_entry(profile_gallery.load_entry(self.entry)).spec

        def race(path, *, read_only=False):
            if path == target and not read_only:
                with closing(connect(target)) as writer:
                    profiles.ProfileStore(writer).create('Concurrent edit', spec)
            return connect(path, read_only=read_only)

        with patch.object(db, 'connect', side_effect=race):
            self.assertEqual(self.verify('--install-profile', sha)['code'], 'install_plan_mismatch')
        self.assertEqual([p.name for p in self.saved()], ['Concurrent edit'])

    def test_signed_entry_must_pass_strict_bundle_screening(self):
        entry = profile_gallery.load_entry(self.entry)
        entry['maintainer'] = 'PRIVATE <script>'
        self.entry = self.home / 'unsafe.json'
        self.entry.write_bytes(json.dumps(entry).encode())
        self.release = self.home / 'other'
        self.pin = self.create()['catalog_sha256']
        self.assertEqual(self.verify('--preview')['code'], 'E_GALLERY_FORBIDDEN')
        self.assertFalse(self.saved())

    def test_other_signed_manifest_same_profile_and_revision(self):
        args = ('--install-profile', self.verify('--preview')['install_sha256'])
        self.release = self.home / 'other'
        self.geo.write_bytes(self.geo.read_bytes().replace(b'2026a', b'2026b'))
        other = self.create()
        self.assertEqual(self.verify(*args)['code'], 'catalog_mismatch')
        self.pin = other['catalog_sha256']
        self.assertEqual(self.verify(*args)['code'], 'install_plan_mismatch')
        self.public.write_text(Ed25519PrivateKey.generate().public_key().public_bytes_raw().hex())
        self.assertEqual(self.verify(*args)['code'], 'invalid_catalog_signature')
        self.assertFalse(self.saved())

    def test_tampering_before_and_during_import(self):
        args = ('--install-profile', self.verify('--preview')['install_sha256'])
        profile = self.release / 'profile.json'
        original = profile.read_bytes()
        profile.write_bytes(original + b' ')
        self.assertEqual(self.verify(*args)['code'], 'asset_mismatch')
        profile.write_bytes(original)
        install = profile_gallery.install

        def change(*args, **kwargs):
            ref = install(*args, **kwargs)
            (self.release / 'geodata.json').write_bytes(b'{}')
            return ref

        with patch.object(profile_gallery, 'install', side_effect=change):
            self.assertEqual(self.verify(*args)['code'], 'changed_file')
        self.assertFalse(self.saved())

    def test_expiry_after_insert_rolls_back(self):
        plan = self.verify('--preview')
        install = profile_gallery.install
        with patch.object(catalog.time, 'time', return_value=plan['issued_at']) as clock:
            def expire(*args, **kwargs):
                ref = install(*args, **kwargs)
                clock.return_value = plan['expires_at']
                return ref

            with patch.object(profile_gallery, 'install', side_effect=expire):
                self.assertEqual(self.verify('--install-profile', plan['install_sha256'])['code'], 'catalog_expired')
        self.assertFalse(self.saved())
