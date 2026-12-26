"""Interrupt the real POSIX launcher exchange, with no pipx process or installation."""
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.delivery import pipx_update as update
from proxy_workbench.vpn.exits import VpnError


@unittest.skipUnless(os.name == 'posix', 'pipx-update activates POSIX symlinks')
class Interrupted(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.entry, self.old = self.home / update.APP, self.home / 'before/bin' / update.APP
        self.old.parent.mkdir(parents=True)
        self.old.write_bytes(b'old')
        self.old.chmod(0o700)
        self.entry.symlink_to(self.old)
        self.args = SimpleNamespace(command='review', app_sha256='a', lock_sha256='b', pipx_sha256='c', confirm=True)
        proof = dict(app_version='999.0.0', key_sha256='d', manifest_sha256='e')
        snapshot = proof, dict(target='test', wheels=0), '', b'', {}
        self.enterContext(patch.object(update, '_snapshot', return_value=snapshot))
        self.enterContext(patch.object(update, '_installer', return_value=self.home / 'pipx'))
        self.enterContext(patch.object(update, '_entry', return_value=(self.entry, self.old, 'approved')))
        self.previous = self.enterContext(patch.object(update, '_launcher', return_value=(self.old, 'approved')))
        self.install = self.enterContext(patch.object(update, '_install', side_effect=self.prepare))
        self.args.plan = self.apply()['plan']
        self.args.command = 'apply'

    def prepare(self, release, *args):
        path = release / 'candidate'
        path.write_bytes(b'new')
        path.chmod(0o700)
        return path

    def apply(self):
        return update._update(self.args, self.entry, self.old, 'approved', self.home / 'data', lambda: {})

    def test_interruption_before_publication_discards_only_staging(self):
        self.install.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.apply()
        self.assertEqual(self.entry.read_bytes(), b'old')
        self.assertEqual(list(self.home.glob('.pwb-*')), [])

    def test_known_stop_blocks_review_and_the_last_step_of_an_offline_update(self):
        data = self.home / 'data'
        data.mkdir()
        marker = data / 'update-rollout.json'

        def stop(*args):
            marker.write_text(json.dumps(dict(restricted='', stopped=['999.0.0'])))
            return self.prepare(*args)

        self.install.side_effect = stop
        with self.assertRaises(VpnError) as error:
            self.apply()
        self.assertEqual(error.exception.code, 'catalog_unpublished')
        self.assertEqual(self.entry.read_bytes(), b'old')
        self.assertEqual(list(self.home.glob('.pwb-*')), [])
        self.args.command = 'review'
        with self.assertRaises(VpnError) as error:
            self.apply()
        self.assertEqual(error.exception.code, 'catalog_unpublished')
        self.install.assert_called_once()
        marker.write_bytes(b'{')
        self.assertEqual(self.apply()['plan'], self.args.plan)

    def test_broken_target_at_commit_restores_last_verified_launcher(self):
        replace = os.replace

        def lose_target(source, target):
            replace(source, target)
            if self.entry.readlink() != self.old:
                candidate = self.entry.readlink()
                candidate.rename(candidate.with_name('lost'))

        with patch.object(os, 'replace', lose_target), self.assertRaises(FileNotFoundError):
            self.apply()
        self.previous.assert_called_once_with(self.old.parents[1], update.PRODUCT_VERSION)
        self.assertEqual(self.entry.read_bytes(), b'old')
        self.assertEqual(list(self.home.glob('.pwb-*')), [])

    def test_changed_previous_program_is_not_reactivated(self):
        self.previous.return_value = (self.old, 'different')
        with patch.object(os, 'access', return_value=False), self.assertRaises(VpnError) as error:
            self.apply()
        self.assertEqual(error.exception.code, 'previous_changed')
        self.assertEqual(self.entry.read_bytes(), b'new')

    def test_competing_link_survives_an_interrupted_rename(self):
        other = self.home / 'other'
        other.write_bytes(b'other')
        replacement = self.home / 'replacement'
        replacement.symlink_to(other)
        replace = os.replace

        def takeover(source, target):
            replace(source, target)
            replace(replacement, target)
            raise InterruptedError

        with patch.object(os, 'replace', takeover), self.assertRaises(InterruptedError):
            self.apply()
        self.assertEqual(self.entry.read_bytes(), b'other')
        self.assertEqual(self.old.read_bytes(), b'old')

    def test_competing_link_through_staging_is_not_left_dangling(self):
        def redirect(release, *args):
            helper = release / 'current'
            helper.symlink_to(self.old)
            replacement = self.home / 'replacement'
            replacement.symlink_to(helper)
            os.replace(replacement, self.entry)
            raise InterruptedError

        self.install.side_effect = redirect
        with self.assertRaises(InterruptedError):
            self.apply()
        self.assertEqual(self.entry.read_bytes(), b'old')

    def test_success_keeps_both_versions_and_the_receipt(self):
        self.assertTrue(self.apply()['applied'])
        self.assertEqual(self.entry.read_bytes(), b'new')
        self.assertEqual(self.old.read_bytes(), b'old')
        self.assertTrue((self.entry.readlink().parent / 'previous.json').is_file())
