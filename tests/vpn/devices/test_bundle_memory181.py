"""Bound the offline device-bundle optimization without changing any verdict."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.vpn.devices import bundle_check as checker
from proxy_workbench.base import memory_limits
from proxy_workbench.vpn import core as vpn_core, distribution as dist
from tests.vpn.devices import test_bundle_snapshots179 as snapshots, test_devicecompat199 as installed


_CAP = '--client-cache-mib'
_MIB = 1024**2


@unittest.skipUnless(sys.platform in ('darwin', 'linux'), 'POSIX bundle staging')
class CacheLimits(unittest.TestCase):
    cli = snapshots.MatrixSnapshots.cli
    pin = snapshots.MatrixSnapshots.pin
    requirements = snapshots.MatrixSnapshots.requirements
    measured = snapshots.MatrixSnapshots.measured

    def setUp(self):
        snapshots.MatrixSnapshots.setUp(self)
        self.available = self.enterContext(patch.object(memory_limits, 'available_memory_bytes', return_value=2**30))

    def test_limit_is_shared_and_never_raises_the_automatic_ceiling(self):
        # Each validator is just over half a MiB. Only one fits in 1 MiB.
        for args in (self.one, self.two):
            path = Path(args[2])
            with path.open('ab') as stream:
                stream.write(b'x' * dist._CHUNK)
            self.export[self.export.index(str(path)) + 1] = hashlib.sha256(path.read_bytes()).hexdigest()
        plan = self.measured(*self.export, _CAP, '0', copies=4, hashes=8)
        self.available.assert_not_called()
        self.assertEqual(self.measured(*self.export, _CAP, '1', copies=3, hashes=5), plan)
        self.available.assert_called_once_with()
        self.assertEqual(self.measured(*self.export, _CAP, '2'), plan)
        self.available.return_value = 4 * _MIB
        self.assertEqual(self.measured(*self.export, _CAP, '144', copies=3, hashes=5), plan)
        for low in (None, 0, _MIB):
            self.available.return_value = low
            self.assertEqual(self.measured(*self.export, copies=4, hashes=8), plan)

    def test_parent_cgroup_limits_even_a_maximum_request(self):
        files = {
            '/proc/meminfo': 'MemAvailable:  1048576 kB',
            '/proc/self/cgroup': '0::/parent/child',
            '/sys/fs/cgroup/parent/child/memory.max': 'max',
            '/sys/fs/cgroup/parent/memory.max': str(128 * _MIB),
            '/sys/fs/cgroup/parent/memory.current': str(127 * _MIB),
        }
        self.available.side_effect = lambda: min(memory_limits._linux_limits())
        with patch.object(memory_limits, '_read', lambda path: files.get(path.as_posix(), '')):
            self.measured(*self.export, _CAP, '144', copies=4, hashes=8)
        self.available.side_effect = MemoryError
        self.measured(*self.export, copies=4, hashes=8)

    def test_batch_can_switch_to_streaming_for_publication(self):
        plan = self.measured(*self.export)
        self.cli(*self.export, '--confirm', plan['confirmation'])
        second = shutil.copytree(self.output, self.home / 'PRIVATE-other-bundle')
        self.base = ['device-bundle', '--confirm-owner', '--confirm-credentials']
        pairs = [arg for path in (self.output, second)
                 for arg in ('--recheck-bundle', str(path), plan['manifest_sha256'])]
        new = self.home / 'PRIVATE-batch'
        issue = [*pairs, *self.options, '--reissue-batch', str(new)]
        again = self.cli(*issue, _CAP, '1')
        with patch.object(checker, '_Blocks', side_effect=AssertionError('unexpected cache')):
            self.assertTrue(self.cli(*issue, '--confirm', again['confirmation'], _CAP, '0')['written'])
        for folder in ('bundle-01', 'bundle-02'):
            self.assertEqual({p.name: p.read_bytes() for p in (new / folder).iterdir()},
                             {p.name: p.read_bytes() for p in self.output.iterdir()})

    def test_invalid_budget_or_scope_fails_before_launch(self):
        with patch.object(subprocess, 'Popen', side_effect=AssertionError('unexpected launch')):
            for extra in (['-1'], ['145'], ['+1'], ['1.5'], ['1', _CAP, '0'],
                          ['0', '--confirm-loopback-check'], ['0', '--verify-files']):
                self.assertEqual(self.cli(*self.export, _CAP, *extra, error=True)['code'], 'invalid_arguments')
            self.assertEqual(self.cli(*self.export[1:], _CAP, '1', error=True)['code'], 'invalid_arguments')
        self.available.assert_not_called()

    def test_capture_failure_restarts_hash_at_zero_and_releases_both_clients(self):
        retained = []

        def write(blocks, block):
            if not blocks:
                retained.append(blocks)
            elif len(retained) == 2:
                raise MemoryError
            blocks.append(block)

        with patch.object(checker._Blocks, 'write', write):
            plan = self.measured(*self.export, copies=3, hashes=9)
        self.assertEqual(retained, [[], []])
        self.assertEqual(plan, self.measured(*self.export))
        wrong = self.export.copy()
        wrong[wrong.index(self.two[2]) + 1] = '0' * 64
        with patch.object(checker._Blocks, 'write', side_effect=MemoryError):
            result = self.cli(*wrong, '--confirm', plan['confirmation'], error=True)
        self.assertEqual(result['clients'][1]['client_check']['status'], 'wrong_hash')
        self.assertFalse(self.output.exists())

    def test_streaming_failure_does_not_run_an_unverified_client(self):
        with (patch.object(dist, '_verify', side_effect=MemoryError),
              patch.object(checker, '_invoke', side_effect=AssertionError('unexpected launch'))):
            result = self.cli(*self.export, error=True)
        self.assertEqual([row['client_check']['status'] for row in result['clients']], ['check_unavailable'] * 2)
        self.assertIsNone(result['confirmation'])
        self.assertFalse(self.output.exists())

    def test_failed_comparison_still_checks_original_and_private_copy_before_reuse(self):
        original = Path(self.one[2])
        data = original.read_bytes()
        compare = checker._compare
        token = self.cli(*self.export)['confirmation']
        for target in ('source', 'copy'):
            def change(stream, blocks):
                if calls.call_count == 3:
                    stream.read(1)
                    raise MemoryError
                return compare(stream, blocks)

            def interfere(command, work, *, version):
                result = invoke(command, work, version=version)
                if launches.call_count == 2:
                    path = original if target == 'source' else work / 'client'
                    path.chmod(0o700)
                    path.write_bytes(data[:-1] + b'y')
                return result

            original.write_bytes(data)
            invoke = checker._invoke
            with (self.subTest(target=target), patch.object(checker, '_compare', side_effect=change) as calls,
                  patch.object(checker, '_invoke', side_effect=interfere) as launches):
                result = self.cli(*self.export, '--confirm', token, error=True)
                self.assertEqual(result['code'], 'plan_changed')
                self.assertEqual((calls.call_count, launches.call_count), (3, 4))
                self.assertFalse(self.output.exists())
                self.assertFalse(list(self.home.glob('pwb-binaries-*')))


@unittest.skipUnless(sys.platform in ('darwin', 'linux') and os.environ.get(installed._ARCHIVE)
                     and os.environ.get(installed._SING), 'requires local pinned Mihomo and sing-box')
class InstalledLimits(unittest.TestCase):
    setUp = installed.InstalledPairTests.setUp
    cli = installed.InstalledPairTests.cli

    def test_streaming_and_reuse_run_the_same_eight_checks_through_reissue(self):
        def measured(*options, stream=False):
            dirs = []
            invoke = checker._invoke

            def run(command, work, *, version):
                if version:
                    self.assertEqual(list(work.iterdir()), [work / 'client'])
                    dirs.append(work)
                return invoke(command, work, version=version)

            with (patch.object(vpn_core, '_stage', wraps=vpn_core._stage) as stages,
                  patch.object(dist, '_verify', wraps=dist._verify) as digests,
                  patch.object(checker, '_invoke', side_effect=run) as launches):
                result = self.cli(*options, _CAP, '0' if stream else '144')
            self.assertEqual((launches.call_count, len(set(dirs))), (8, 6))
            self.assertFalse(any(d.exists() for d in dirs))
            # A tight host can force streaming even at 144 MiB. Verify the
            # exact count for whichever pinned binaries fit on this run.
            cached = {c.args[2] for c in digests.call_args_list if c.kwargs.get('output') is not None}
            if stream:
                self.assertFalse(cached)
            mihomo = self.mihomo[3] in cached
            sing = self.sing[3] in cached
            self.assertEqual(stages.call_count, 6 - 3 * mihomo - sing)
            self.assertEqual(digests.call_count, 16 - 7 * mihomo - 3 * sing)
            return result

        opts = [*self.mihomo, *self.sing]
        export = ['--require-client-matrix', '--client', 'clash', '--client', self.target, *opts]
        plan = measured(*export)
        measured(*export, '--confirm', plan['confirmation'], stream=True)
        self.base = ['device-bundle', '--recheck', str(self.output), '--manifest-sha256', plan['manifest_sha256'],
                     '--confirm-owner', '--confirm-credentials']
        measured(*opts, stream=True)
        new = self.home / 'PRIVATE-new'
        issue = [*opts, '--reissue', str(new)]
        again = measured(*issue, stream=True)
        measured(*issue, '--confirm', again['confirmation'])
        self.assertEqual({p.name: p.read_bytes() for p in self.output.iterdir()},
                         {p.name: p.read_bytes() for p in new.iterdir()})
