"""Path and handle timestamps can have different meanings on Windows."""
import os
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.network.corporate import ca as corporate_ca
from proxy_workbench.proxies.checks.geography import geoip
from proxy_workbench.base import paths
from proxy_workbench.delivery import portable_wheels, update_preflight
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.workspace import transfer as workspace_transfer, upgrade as workspace_upgrade


class FileIdentity(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'input'
        self.path.write_bytes(b'local sample')
        self.path.chmod(0o600)

    def test_comparable_file_stamps_preserve_identity_and_posix_changes(self):
        values = dict(st_mode=0o100600, st_ino=12, st_dev=11, st_nlink=1, st_mtime_ns=101, st_size=2, st_birthtime_ns=55)
        path = SimpleNamespace(**values, st_ctime_ns=55)
        handle = SimpleNamespace(**values, st_ctime_ns=200)
        for stamp in (workspace_transfer._stat_stamp, workspace_upgrade._stat_stamp,
                      geoip._file_revision, update_preflight._file_stamp):
            with self.subTest(stamp=stamp.__module__):
                with patch.object(paths, 'os', SimpleNamespace(name='nt')):
                    self.assertEqual(stamp(path), stamp(handle))
                    for key in ('st_ino', 'st_mtime_ns', 'st_size', 'st_birthtime_ns'):
                        changed = SimpleNamespace(**(vars(handle) | {key: 999}))
                        self.assertNotEqual(stamp(path), stamp(changed))
                    old_windows = SimpleNamespace(st_ctime_ns=55)
                    self.assertEqual(paths.snapshot_time_ns(old_windows), 55)
                with patch.object(paths, 'os', SimpleNamespace(name='posix')):
                    self.assertNotEqual(stamp(path), stamp(handle))

    def samples(self, *, change=False):
        real = os.fstat
        calls = 0

        def handle(fd):
            nonlocal calls
            calls += 1
            fields, named = real(fd).__reduce__()[1]
            named['st_ctime_ns'] += 1000 + (calls if change else 0)
            return os.stat_result(fields, named)
        return patch.object(os, 'fstat', side_effect=handle)

    def test_readers_compare_handle_change_times_with_handles(self):
        raw = self.path.read_bytes()
        with self.samples():
            self.assertEqual(corporate_ca._read(self.path), raw)
            self.assertEqual(portable_wheels._read(self.path, 32), raw)
            with vpn_distribution._read(self.path) as (stream, info):
                self.assertEqual(info.st_size, len(raw))
                self.assertEqual(stream.read(), raw)

    def test_metadata_change_during_read_is_still_refused(self):
        with self.samples(change=True):
            with self.assertRaisesRegex(corporate_ca.CorporateCAError, 'pem_changed'):
                corporate_ca._read(self.path)
            with self.assertRaisesRegex(portable_wheels.WheelError, 'changed_file'):
                portable_wheels._read(self.path, 32)
            with self.assertRaisesRegex(vpn_distribution.VpnError, 'changed_file'):
                with vpn_distribution._read(self.path) as (stream, _):
                    stream.read()
