"""Private Windows DNS publications. Synthetic CA, signed local releases, loopback only."""
import hashlib
import json
import os
import stat
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path, PureWindowsPath
from unittest.mock import Mock, patch

from proxy_workbench import dns_lab as lab
from proxy_workbench import dns_lab_windows as win
from proxy_workbench import file_vault, region_presets, ssh_port_windows
from tests import test_dnsactivation207 as simulation
from tests import test_region_dns185 as fixture
from tests.module_aliases import aliases


class WindowsPaths(unittest.TestCase):
    def test_refuse_nonlocal_or_ambiguous_path_before_traversal(self):
        class Path(PureWindowsPath):
            def absolute(self):
                return self

        with (patch.object(win, 'Path', Path),
              patch.object(win.c, 'WinDLL', create=True) as dll):
            for raw in (r'\\server\share\input', r'\\?\C:\device.yaml', 'C:input', r'\input',
                        r'C:\cases\..\input', r'C:\NUL.json', r'C:\file:stream', 'C:/input.'):
                with self.subTest(raw=raw), self.assertRaises(ValueError):
                    win.fixed_path(raw)
            dll.assert_not_called()
            local = r'D:\Мой стенд\input.yaml'
            dll.return_value.GetDriveTypeW.return_value = 4
            with self.assertRaises(ValueError):
                win.fixed_path(local)
            dll.return_value.GetDriveTypeW.return_value = 3
            self.assertEqual(win.fixed_path(local), Path(local))

    def test_pin_denies_elevation_public_acl_and_reparse_components(self):
        class Path(PureWindowsPath):
            def absolute(self):
                return self

            def resolve(self, *, strict):
                return self

            def lstat(self):
                kind = stat.S_IFREG if self.suffix else stat.S_IFDIR
                return Mock(st_mode=kind, st_ino=10, st_nlink=1, st_file_attributes=0)

        path = Path(r'C:\stand\input.yaml')
        api = Mock()
        api.GetDriveTypeW.return_value = 3
        def volume(root, name, count, serial, limit, flags, filesystem, size):
            flags._obj.value = 8
            return True

        api.GetVolumeInformationW.side_effect = volume
        api.GetFileAttributesW.return_value = 0
        api.CreateFileW.side_effect = [10, 11, 12, 13, 14]
        with (patch.object(win, 'Path', Path),
              patch.object(win.c, 'WinDLL', create=True, return_value=api),
              patch.object(ssh_port_windows, '_user', return_value=simulation._SID) as user,
              patch.object(ssh_port_windows, '_descriptor', return_value=simulation._ACL) as acl):
            with win._pin(path, directory=False):
                api.CloseHandle.assert_not_called()
                directory, leaf = api.CreateFileW.call_args_list
                self.assertEqual(directory.args[2], 3)
                self.assertEqual(leaf.args[2], 1)
                self.assertEqual(leaf.args[5], 0x00200000)
            self.assertEqual(api.CloseHandle.call_count, 2)
            acl.return_value = simulation._ACL.replace(';;;SY', ';;;WD')
            with self.assertRaisesRegex(lab.LabInputError, 'unsafe_storage'), win._pin(path, directory=False):
                self.fail('accepted shared ACL')
            acl.return_value = simulation._ACL
            api.GetFileAttributesW.return_value = stat.FILE_ATTRIBUTE_REPARSE_POINT
            with self.assertRaisesRegex(lab.LabInputError, 'unsafe_storage'), win._pin(path, directory=False):
                self.fail('traversed a junction')
            api.GetFileAttributesW.return_value = 0
            user.side_effect = ValueError('ordinary_user_required')
            with self.assertRaisesRegex(lab.LabInputError, 'unsafe_storage'), win._pin(path, directory=False):
                self.fail('accepted elevated user')
            self.assertEqual(api.CloseHandle.call_count, 5)
            self.assertEqual(api.CreateFileW.call_count, 5)
            user.side_effect = None
            api.GetVolumeInformationW.side_effect = None
            with self.assertRaisesRegex(lab.LabInputError, 'unsafe_storage'), win._pin(path, directory=False):
                self.fail('accepted volume without ACL support')

    def test_short_name_must_expand_to_exact_pinned_path(self):
        class Path(PureWindowsPath):
            def resolve(self, *, strict):
                return Path(r'C:\Users\Runner Account\Temp')

        path = Path(r'C:\Users\RUNNER~1\Temp')
        api = Mock()

        def expand(source, buffer, length):
            self.assertEqual(source, str(path))
            buffer.value = expanded
            return len(expanded)

        api.GetLongPathNameW.side_effect = expand
        with patch.object(win, 'Path', Path):
            expanded = str(path.resolve(strict=True))
            self.assertTrue(win._canonical(path, api))
            expanded = r'C:\Users\Other\Temp'
            self.assertFalse(win._canonical(path, api))
            expanded = ''
            self.assertFalse(win._canonical(path, api))

    def test_private_sibling_closed_bytes_and_last_approval_before_rename(self):
        from proxy_workbench import private_storage_windows as storage
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        target, original = folder / 'selection.json', b'{"choice":1}'
        if os.name != 'nt':
            # Exercise the actual write, close, readback and publication here.
            # Only Win32 handle creation and inspection need a stand-in.
            from proxy_workbench import corporate_bundle
            self.enterContext(patch.object(os, 'O_BINARY', 0, create=True))
            self.enterContext(patch.object(corporate_bundle, '_publish',
                                           lambda fd, src, dst: simulation.SimulatedWindows.move(src, dst)))
            api = self.enterContext(patch.object(storage, '_Windows')).return_value
            api._attributes.return_value = nullcontext(object())
            self.enterContext(aliases({'msvcrt': Mock(open_osfhandle=lambda fd, flags: fd)}))

            def create(path, access, share, attrs, mode, flags, template):
                self.assertEqual((access, share, mode, flags), (0xC0000000, 0, 1, 0x00200000))
                return os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)

            api.kernel.CreateFileW.side_effect = create

        def reject():
            self.assertFalse(target.exists())
            raise lab.LabInputError('profile_input_changed')

        parent = folder.lstat()
        with self.assertRaisesRegex(lab.LabInputError, 'profile_input_changed'):
            win.publish_file(target, parent, original, reject)
        self.assertEqual(list(folder.iterdir()), [])
        win.publish_file(target, parent, original, lambda: self.assertFalse(target.exists()))
        with self.assertRaises(FileExistsError):
            win.publish_file(target, parent, b'other', lambda: None)
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(list(folder.iterdir()), [target])
        stamp = win.transfer._stat_stamp(target.lstat())
        with self.assertRaisesRegex(lab.LabInputError, 'plan_changed'):
            win.publish_file(target, parent, b'new', lambda: None, previous_stamp=())
        self.assertEqual(target.read_bytes(), original)
        win.publish_file(target, parent, b'new', lambda: None, previous_stamp=stamp)
        self.assertEqual(target.read_bytes(), b'new')

    def test_bundle_rechecks_closed_files_before_publishing(self):
        from proxy_workbench import corporate_bundle
        from proxy_workbench import private_storage_windows as storage
        folder = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        target, parent = folder / 'desktop', folder.lstat()
        files = {'device.yaml': b'device', 'gateway.json': b'{}'}
        if os.name != 'nt':
            self.enterContext(patch.object(corporate_bundle, '_publish',
                                           lambda fd, src, dst: simulation.SimulatedWindows.move(src, dst)))
            api = self.enterContext(patch.object(storage, '_Windows')).return_value
            api._attributes.return_value = nullcontext(object())
            api.kernel.CreateDirectoryW.side_effect = lambda path, attrs: not os.mkdir(path, 0o700)

        def tamper():
            stage, = folder.glob('.pwb-device-*')
            (stage / 'gateway.json').write_bytes(b'[]')

        with self.assertRaises(ValueError):
            win.publish_bundle(target, parent, files, tamper)
        self.assertEqual(list(folder.iterdir()), [])
        win.publish_bundle(target, parent, files, lambda: self.assertFalse(target.exists()))
        self.assertEqual({p.name: p.read_bytes() for p in target.iterdir()}, files)

    def test_datagram_size_error_is_not_a_transport_failure(self):
        error = OSError()
        error.winerror = 10040
        with patch.object(lab.socket, 'socket') as create:
            create.return_value.__enter__.return_value.recv.side_effect = error
            with self.assertRaises(lab._Oversized):
                lab._exchange_udp(1234, b'q', lab.time.monotonic() + 1)
            error.winerror = 10054
            with self.assertRaises(OSError):
                lab._exchange_udp(1234, b'q', lab.time.monotonic() + 1)


@unittest.skipUnless(file_vault.supported(), 'file vault required')
class RegionalRecovery(simulation.SimulatedWindows):
    prepare = fixture.RegionalDesktopPair.prepare
    install = fixture.RegionalDesktopPair.install
    cli = fixture.RegionalDesktopPair.cli

    def setUp(self):
        fixture.RegionalDesktopPair.setUp(self)
        # On Windows keep the native handles, ownership checks and MoveFileEx.
        if os.name != 'nt':
            self.simulate()
        command = fixture.RegionalDesktopPair.refresh_args(self)
        digest = hashlib.sha256((self.data / 'package.json').read_bytes()).hexdigest()
        self.command = command + ['--region-sha256', digest]

    def test_interruption_requires_new_measurement_and_exact_release(self):
        move = win._move

        def interrupt(source, target):
            move(source, target)
            raise OSError

        with region_presets._install_lock(self.data / 'region-presets', blocking=False):
            self.assertEqual(self.cli(self.command, 2)['reason'], 'storage_error')
        self.assertIsNone(win.pending(self.folder))
        with patch.object(win, '_move', interrupt):
            self.assertEqual(self.cli(self.command, 2)['reason'], 'output_unwritable')
        self.assertFalse(self.folder.exists())
        backup = win.pending(self.folder)
        self.assertEqual(self.before, {p.name: p.read_bytes() for p in backup.iterdir()})
        self.server.received.clear()
        self.assertEqual(self.cli(self.command[:-1] + ['0' * 64], 2)['reason'], 'release_digest_mismatch')
        self.assertEqual(self.server.received, [])
        with patch.object(self.server, 'zone', self.answers(A=[])):
            self.assertEqual(self.cli(self.command, 1)['profile']['reason'], 'no_eligible_server')
        self.assertTrue(backup.exists())
        self.assertFalse(self.folder.exists())
        self.assertEqual(self.cli(self.command)['profile']['status'], 'updated')
        self.assertEqual(len(self.server.received), 4)
        self.assertFalse(backup.exists())
        selection = json.loads((self.folder / 'gateway.json').read_bytes())
        self.assertEqual(selection['transport'], 'doh')
        self.assertEqual(selection['server'], self.server.address)
        self.assertEqual(self.cli(self.command)['profile']['status'], 'unchanged')

    def test_keep_backup_if_new_files_change_during_move(self):
        move = win._move

        def change(source, target):
            move(source, target)
            if target == self.folder:
                (target / 'mihomo.json').write_bytes(b'changed')

        with patch.object(win, '_move', change):
            self.assertEqual(self.cli(self.command, 2)['reason'], 'pair_changed')
        backup = win.pending(self.folder)
        self.assertEqual(self.before, {p.name: p.read_bytes() for p in backup.iterdir()})
        self.server.received.clear()
        self.assertEqual(self.cli(self.command, 2)['reason'], 'pair_changed')
        self.assertEqual(self.server.received, [])
        self.assertTrue(backup.exists())
