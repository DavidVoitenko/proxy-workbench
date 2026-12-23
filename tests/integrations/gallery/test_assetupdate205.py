"""Approved subsets of a signed gallery, with isolated keys, files and Workbench databases."""
from contextlib import closing, redirect_stdout
import io
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench import __main__ as cli
from proxy_workbench.base.storage import db
from proxy_workbench.integrations.gallery import profiles as profile_gallery
from proxy_workbench.proxies.checks import profiles


class SignedBatchTests(unittest.TestCase):
    def setUp(self):
        for call in ('socket.getaddrinfo', 'socket.socket.connect', 'subprocess.Popen'):
            self.enterContext(patch(call, side_effect=AssertionError(call)))
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.data = self.home / 'workbench'
        self.data.mkdir()
        db.migrate(self.data)
        self.release = self.home / 'release'
        key = Ed25519PrivateKey.generate()
        self.seed = key.private_bytes_raw().hex()
        self.public = self.home / 'test.pub'
        self.public.write_text(key.public_key().public_bytes_raw().hex())
        self.entries = [profile_gallery.load_entry(profile_gallery.DEFAULT_GALLERY / (name + '.json'))
                        for name in ('demo-public-api', 'demo-status-page', 'service-basic')]
        self.chosen = [e['id'] for e in self.entries[:2]]
        self.pin = self.create(self.entries)['catalog_sha256']
        with closing(db.connect(self.data)) as conn:
            store = profiles.ProfileStore(conn)
            store.create('Local', profile_gallery.validate_entry(self.entries[0]).spec, is_default=True)
            self.original = store.default().as_dict()

    def invoke(self, *args):
        buf = io.StringIO()
        stdin = io.TextIOWrapper(io.BytesIO(self.seed.encode() if args[0] == 'create' else b''))
        with stdin, redirect_stdout(buf), patch.object(sys, 'stdin', stdin):
            rc = cli.main(['asset-catalog', *map(str, args), '--version', '7', '--public-key-file', str(self.public)])
        for marker in (str(self.home), self.seed, 'example.invalid', 'PRIVATE'):
            self.assertNotIn(marker, buf.getvalue())
        report = json.loads(buf.getvalue())
        self.assertEqual(rc, 0 if report['ok'] else 1)
        return report

    def create(self, entries):
        path = self.home / 'gallery.json'
        path.write_text(json.dumps(entries))
        return self.invoke('create', '--output', self.release, '--key-stdin', '--asset', 'profile_bundle', path,
                           '--asset', 'profile', profile_gallery.DEFAULT_GALLERY / 'service-basic.json')

    def verify(self, *args, ids=None, data=None):
        selection = self.chosen if ids is None else ids
        flags = [value for entry_id in selection for value in ('--profile-id', entry_id)]
        return self.invoke('verify', '--directory', self.release, '--confirm-sha256', self.pin,
                           '--db', data or self.data, *flags, *args)

    def saved(self):
        with closing(db.connect(self.data, read_only=True)) as conn:
            store = profiles.ProfileStore(conn)
            self.assertEqual(store.default().as_dict(), self.original)
            return [record for record in store.list(include_archived=True) if not record.is_default]

    def test_select_install_archive(self):
        review = self.invoke('verify', '--directory', self.release, '--preview')
        self.assertEqual([p['id'] for p in review['preview']['profile_bundle']], self.chosen + ['service-basic'])
        self.assertNotIn('install_sha256', review)
        plan = self.verify('--preview', ids=self.chosen[::-1])
        self.assertEqual(plan['code'], 'profiles_planned')
        self.assertFalse(plan['applied'])
        self.assertEqual([p['id'] for p in plan['profiles']], self.chosen)
        self.assertFalse(self.saved())
        installed = self.verify('--install-profiles', plan['install_sha256'])
        self.assertEqual(installed['code'], 'profiles_installed')
        self.assertEqual({(p.profile_id, p.digest) for p in self.saved()},
                         {(row['profile_id'], row['digest']) for row in installed['profiles']})
        self.assertEqual(self.verify('--preview')['code'], 'profile_conflict')
        archive = ('--archive-profiles', installed['archive_sha256'])
        self.assertEqual(self.verify(*archive, ids=self.chosen[:1])['code'], 'archive_plan_mismatch')
        self.assertEqual(self.verify('--archive-profiles', plan['install_sha256'])['code'], 'archive_plan_mismatch')
        self.assertFalse(any(p.archived for p in self.saved()))
        self.assertEqual(self.verify(*archive)['code'], 'profiles_archived')
        self.assertEqual([p.archived for p in self.saved()], [True, True])
        self.assertEqual(self.verify(*archive)['code'], 'archive_plan_mismatch')
        self.assertEqual(self.verify('--preview')['code'], 'profile_conflict')

    def test_selection_and_database_pins(self):
        for ids in (self.chosen * 2, ['PRIVATE'], self.chosen + ['missing']):
            self.assertEqual(self.verify('--preview', ids=ids)['code'], 'invalid_profile_selection')
        self.assertEqual(self.verify('--install-profiles', self.pin, ids=[])['code'], 'profile_selection_required')
        self.assertEqual(self.verify('--install-profile', self.pin)['code'], 'invalid_profile_selection')
        pin = self.verify('--preview')['install_sha256']
        apply = ('--install-profiles', pin)
        for ids in (self.chosen[:1], self.chosen + ['service-basic']):
            self.assertEqual(self.verify(*apply, ids=ids)['code'], 'install_plan_mismatch')
        self.assertEqual(self.verify('--install-profile', pin, ids=[])['code'], 'install_plan_mismatch')
        other = self.home / 'other'
        db.migrate(other)
        self.assertEqual(self.verify(*apply, data=other)['code'], 'install_plan_mismatch')
        self.assertFalse(self.saved())

    def test_malformed_and_duplicate_entries_rejected_before_publication(self):
        self.release = self.home / 'rejected'
        for invalid in ([], self.entries[0], self.entries * 2, self.entries + [dict(self.entries[0], id='shadow')]):
            self.assertEqual(self.create(invalid)['code'], 'invalid_asset')
            self.assertFalse(self.release.exists())

    def test_second_insert_failure_and_changed_release_roll_back_all(self):
        apply = ('--install-profiles', self.verify('--preview')['install_sha256'])
        install = profile_gallery.install
        calls = []

        def fail_second(*args, **kwargs):
            if calls:
                raise sqlite3.OperationalError('PRIVATE')
            calls.append(install(*args, **kwargs))
            return calls[0]

        with patch.object(profile_gallery, 'install', side_effect=fail_second):
            self.assertEqual(self.verify(*apply)['code'], 'profile_database_unavailable')
        self.assertEqual(len(calls), 1)
        self.assertFalse(self.saved())

        def change_release(*args, **kwargs):
            ref = install(*args, **kwargs)
            (self.release / 'profile.json').write_bytes(b'{}')
            return ref

        with patch.object(profile_gallery, 'install', side_effect=change_release):
            self.assertEqual(self.verify(*apply)['code'], 'changed_file')
        self.assertEqual(self.verify(*apply)['code'], 'asset_mismatch')
        self.assertFalse(self.saved())

    def test_archive_rechecks_library_under_writer_lock(self):
        installed = self.verify('--install-profiles', self.verify('--preview')['install_sha256'])
        archive = ('--archive-profiles', installed['archive_sha256'])
        connect = db.connect
        profile_id = installed['profiles'][1]['profile_id']

        def race(path, *, read_only=False):
            if path == self.data / db.DB_FILENAME and not read_only:
                with closing(connect(path)) as writer:
                    store = profiles.ProfileStore(writer)
                    store.update(profile_id, store.head(profile_id).spec, name='Changed locally')
            return connect(path, read_only=read_only)

        with patch.object(db, 'connect', side_effect=race):
            self.assertEqual(self.verify(*archive)['code'], 'archive_plan_mismatch')
        saved = self.saved()
        self.assertIn('Changed locally', [p.name for p in saved])
        self.assertFalse(any(p.archived for p in saved))
