"""Public CLI, private synthetic profiles and no real network or credentials."""
import io
import os
import unittest
from contextlib import redirect_stderr
from unittest.mock import patch

from proxy_workbench import __main__
from proxy_workbench.base import local_files as corporate_bundle
from proxy_workbench.network.corporate import pac_fetch as corporate_pac_fetch, pac_update as corporate_pac_update
from tests.network.corporate import test_pac_update194 as setup


OFFICE = setup.PROXY
REMOTE = 'https://remote.corp.example:9443'
OLD = setup.NEW
NEW = OLD.replace(b'proxy.corp.example:8443', b'remote.corp.example:9443')
pin = setup.pin


class PersonalRotation(unittest.TestCase):
    cli = setup.PersonalUpdate.cli

    def setUp(self):
        setup.PersonalUpdate.setUp(self)
        self.path.write_bytes(OLD)
        self.candidate = self.data / 'approved.pac'
        self.candidate.write_bytes(NEW)
        self.candidate.chmod(0o600)
        self.backup = self.path.with_name(f'previous-{pin(OLD)}.pac')
        self.base = self.command(self.candidate, OLD, OFFICE, NEW, REMOTE)
        self.get.return_value = NEW

    def command(self, source, before, previous, after, proxy):
        return ['pac-review', '--personal-pac', str(self.data), '--pac', str(source),
                '--expect-pac-sha256', pin(before), '--confirm-sha256', pin(after),
                '--expect-proxy', previous, '--approved-proxy', proxy,
                '--confirm-owned-host', setup.FIRST, '--confirm-owned-host', setup.SECOND,
                '--keep-previous']

    def confirm(self, args):
        preview = self.cli('pac_update_preview', args)
        return [*args, '--confirm-update-sha256', preview['update_sha256']]

    def test_change_office_proxy_and_restore_previous_offline(self):
        report = self.cli('pac_update_preview')
        self.assertTrue(report['upstream_changed'])
        self.assertEqual(report['previous_proxy_scheme'], 'https')
        self.assertEqual(report['proxy_scheme'], 'https')
        self.assertEqual(report['summary']['proxy_changed'], 2)
        self.assertEqual([row['change'] for row in report['rows']], ['proxy_changed'] * 2)
        self.assertTrue(report['keep_previous'])
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.path.read_bytes(), OLD)
        args = [*self.base, '--confirm-update-sha256', report['update_sha256']]
        self.assertEqual(self.cli('pac_updated', args)['backup_sha256'], pin(OLD))
        self.assertEqual(self.backup.read_bytes(), OLD)
        if os.name == 'posix':
            self.assertEqual(self.backup.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.path.read_bytes(), NEW)
        rollback = self.command(self.backup, NEW, REMOTE, OLD, OFFICE)
        self.cli('pac_update_mismatch', rollback + args[-2:])
        self.cli('pac_updated', self.confirm(rollback))
        self.assertEqual(self.path.read_bytes(), OLD)
        self.assertEqual(self.path.with_name(f'previous-{pin(NEW)}.pac').read_bytes(), NEW)
        # Reusing a matching backup never replaces it.
        old_stat = self.backup.stat()
        self.cli('pac_updated', self.confirm(self.base))
        self.assertTrue(os.path.samestat(old_stat, self.backup.stat()))
        self.get.assert_not_called()

    def test_both_policies_must_be_authorized_and_each_stays_on_one_proxy(self):
        without_old = [arg for arg in self.base if arg not in ('--expect-proxy', OFFICE)]
        self.assertEqual(self.cli('proxy_not_approved', without_old)['source'], 'previous_pac')
        self.cli('invalid_approved_proxy', ['https://secret@a.example:8080' if a == OFFICE else a for a in self.base])
        for branch, failure in ((b'if(false) return "HTTPS proxy.corp.example:8443";', 'proxy_not_approved'),
                                (b'if(false) return "DIRECT";', 'direct_not_allowed'),
                                (b'if(isResolvable(host)) return "DIRECT";', 'unsupported_function')):
            raw = NEW[:-1] + branch + b'}'
            self.candidate.write_bytes(raw)
            self.cli(failure, [pin(raw) if a == pin(NEW) else a for a in self.base])
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.path.read_bytes(), OLD)
        self.get.assert_not_called()

    def test_local_approval_pins_source_identity_destination_and_storage_choice(self):
        args = self.confirm(self.base)
        for old, new in ((REMOTE, OFFICE), (str(self.candidate), str(self.path))):
            self.cli('pac_update_mismatch', [new if arg == old else arg for arg in args])
        self.cli('pac_update_mismatch', [a for a in args if a != '--keep-previous'])
        self.candidate.rename(self.data / 'archive.pac')
        self.candidate.write_bytes(NEW)
        self.candidate.chmod(0o600)
        self.assertEqual(self.cli('pac_update_mismatch', args)['installed_pac'], 'previous')
        self.cli('pac_pin_required', [a for a in self.base if a not in ('--confirm-sha256', pin(NEW))])
        self.assertFalse(self.backup.exists())
        self.get.assert_not_called()

    def test_colliding_snapshot_or_failed_commit_cannot_overwrite_existing_files(self):
        args = self.confirm(self.base)
        self.backup.write_bytes(b'wrong')
        self.backup.chmod(0o600)
        self.assertEqual(self.cli('pac_backup_failed', args)['installed_pac'], 'previous')
        self.assertEqual(self.backup.read_bytes(), b'wrong')
        self.backup.rename(self.data / 'wrong.pac')
        with patch.object(os, 'replace', side_effect=OSError('secret')):
            result = self.cli('pac_update_failed', args)
        self.assertEqual(result['installed_pac'], 'previous')
        self.assertEqual(result['backup_sha256'], pin(OLD))
        self.assertEqual(self.backup.read_bytes(), OLD)
        self.assertEqual(self.path.read_bytes(), OLD)
        self.get.assert_not_called()

    def test_changed_files_during_commit_revoke_approval(self):
        args = self.confirm(self.base)
        write = corporate_bundle._write

        def edit(*options):
            write(*options)
            if options[2] == NEW:
                self.backup.write_bytes(b'changed')

        with patch.object(corporate_bundle, '_write', side_effect=edit):
            result = self.cli('pac_changed', args)
            self.assertEqual(result['installed_pac'], 'previous')
            self.assertNotIn('backup_sha256', result)
        self.assertEqual(self.path.read_bytes(), OLD)
        self.get.assert_not_called()

    def test_equal_length_change_with_unchanged_stamp_revokes_commit(self):
        write = corporate_bundle._write
        real_stamp = corporate_pac_update._stamp
        for target, original, installed, has_backup in (
                (self.backup, OLD, 'previous', False),
                (self.candidate, NEW, 'previous', True),
                (self.path, OLD, 'unverified', True)):
            with self.subTest(target=target.name):
                if self.backup.exists():
                    self.backup.unlink()
                self.path.write_bytes(OLD)
                self.path.chmod(0o600)
                self.candidate.write_bytes(NEW)
                self.candidate.chmod(0o600)
                args = self.confirm(self.base)
                replaced = original[:-1] + b' '
                self.assertEqual(len(replaced), len(original))
                stamps = {}

                def frozen(file):
                    key = os.path.normcase(os.path.abspath(file))
                    return stamps.setdefault(key, real_stamp(file))

                def edit(*options):
                    write(*options)
                    if options[2] == NEW:
                        target.write_bytes(replaced)

                with patch.object(corporate_bundle, '_write', side_effect=edit):
                    with patch.object(corporate_pac_update, '_stamp', side_effect=frozen):
                        result = self.cli('pac_changed', args)
                self.assertEqual(result['installed_pac'], installed)
                self.assertEqual('backup_sha256' in result, has_backup)
                if has_backup:
                    self.assertEqual(result['backup_sha256'], pin(OLD))
                self.assertEqual(target.read_bytes(), replaced)
                self.assertEqual(self.path.read_bytes(), replaced if target == self.path else OLD)
        self.get.assert_not_called()

    def test_remote_update_keeps_previous_on_transport_failure_or_detects_concurrent_edit(self):
        args = self.base[:3] + ['--pac-url', setup.URL, '--confirm-pac-url', setup.URL] + self.base[5:]
        confirmed = self.confirm(args)
        self.get.side_effect = corporate_pac_fetch.DownloadError('pac_download_failed')
        self.assertEqual(self.cli('pac_download_failed', confirmed)['installed_pac'], 'previous')
        self.assertFalse(self.backup.exists())

        def edit(*args, **kwargs):
            self.path.write_bytes(OLD + b' ')
            return NEW

        self.get.side_effect = edit
        self.assertEqual(self.cli('pac_changed', confirmed)['installed_pac'], 'unverified')
        self.assertEqual(self.path.read_bytes(), OLD + b' ')
        self.assertFalse(self.backup.exists())

    def test_options_do_not_apply_to_preview_or_connect(self):
        for extra in (['--keep-previous'], ['--expect-proxy', OFFICE]):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                __main__.main(['pac-review', '--pac', str(self.path), '--url', setup.URL, *extra])
            self.assertEqual(exc.exception.code, 2)
        self.get.assert_not_called()
