"""Count and challenge executable reads through the offline matrix CLI."""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_check as checker
from proxy_workbench.vpn import core as vpn_core, distribution as vpn_distribution
from proxy_workbench.workspace import guard as workspace_guard
from tests.vpn.devices import test_proof227 as matrix


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class MatrixSnapshots(unittest.TestCase):
    cli = matrix.MatrixTests.cli
    pin = matrix.MatrixTests.pin
    requirements = matrix.MatrixTests.requirements

    def setUp(self):
        matrix.MatrixTests.setUp(self)
        self.enterContext(patch.object(tempfile, 'tempdir', str(self.home)))
        self.export.insert(0, '--require-client-matrix')
        # Make both comparisons span more than one hashing block.
        for args in (self.one, self.two):
            path = Path(args[2])
            with path.open('ab') as stream:
                stream.write(b'\n#' + b'x' * vpn_distribution._CHUNK)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            for options in (self.options, self.export, args):
                options[options.index(str(path)) + 1] = digest

    def measured(self, *args, copies=2, hashes=2):
        workdirs = []
        invoke = checker._invoke

        def run(command, work, *, version):
            if version:
                self.assertEqual(list(work.iterdir()), [work / 'client'])
                workdirs.append(work)
            return invoke(command, work, version=version)

        with (patch.object(vpn_core, '_stage', wraps=vpn_core._stage) as stages,
              patch.object(vpn_distribution, '_verify', wraps=vpn_distribution._verify) as digests,
              patch.object(checker, '_invoke', side_effect=run) as launches):
            result = self.cli(*args)
        self.assertEqual((stages.call_count, digests.call_count), (copies, hashes))
        self.assertEqual((len(set(workdirs)), launches.call_count), (4, 6))
        self.assertFalse(any(path.exists() for path in workdirs))
        self.assertFalse(list(self.home.glob('pwb-binaries-*')))
        return result

    def test_one_copy_and_hash_per_pin_per_command_including_saved_matrix(self):
        plan = self.measured(*self.export)
        publish = checker.corporate_bundle._publish

        def check_cleanup(*args):
            self.assertFalse(list(self.home.glob('pwb-binaries-*')))
            return publish(*args)

        with patch.object(checker.corporate_bundle, '_publish', side_effect=check_cleanup):
            self.assertTrue(self.measured(*self.export, '--confirm', plan['confirmation'])['written'])
        self.base = ['device-bundle', '--recheck', str(self.output), '--manifest-sha256', plan['manifest_sha256'],
                     '--confirm-owner', '--confirm-credentials']
        self.assertTrue(self.measured(*self.options)['ok'])
        issue = [*self.options, '--reissue', str(self.home / 'PRIVATE-new')]
        again = self.measured(*issue)
        self.assertTrue(self.measured(*issue, '--confirm', again['confirmation'])['written'])

    def test_budget_and_hard_link_fallback_keep_both_hashes_per_fresh_copy(self):
        with patch.object(checker, '_SNAPSHOT_BUDGET', 1):
            self.measured(*self.export, copies=4, hashes=8)
        os.link(self.one[2], self.home / 'PRIVATE-link')
        self.measured(*self.export, copies=3, hashes=5)

    def test_no_changed_source_or_private_copy_can_run_again_even_with_matching_stamps(self):
        confirm = ['--confirm', self.cli(*self.export)['confirmation']]
        invoke = checker._invoke
        source = Path(self.one[2])
        original = source.read_bytes()
        for change in ('source', 'copy', 'release'):
            def interfere(command, work, *, version):
                result = invoke(command, work, version=version)
                if calls.call_count == 2 and change != 'release':
                    self.assertFalse(version)
                    target = source if change == 'source' else work / 'client'
                    before = target.stat()
                    target.chmod(0o700)
                    target.write_bytes(original[:-1] + b'y')
                    target.chmod(before.st_mode)
                    os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))
                if calls.call_count == 5 and change == 'release':
                    return b'sing-box version 1.14.0'
                return result

            source.write_bytes(original)
            with (self.subTest(change=change),
                  patch.object(workspace_guard, '_stat_stamp', return_value=()),
                  patch.object(checker, '_invoke', side_effect=interfere) as calls):
                result = self.cli(*self.export, *confirm, error=True)
                self.assertEqual(result['code'], 'plan_changed')
                self.assertEqual(calls.call_count, 5 if change == 'release' else 4)
                self.assertFalse(self.output.exists())
                self.assertFalse(list(self.home.glob('.pwb-device-*')))
                self.assertFalse(list(self.home.glob('pwb-binaries-*')))
