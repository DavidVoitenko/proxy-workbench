"""Windows private store checks run on the CI matrix, including 3.11 and 3.12."""
from contextlib import closing, contextmanager
import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path, PureWindowsPath
import re
import sqlite3
import stat
import tempfile
import unittest
from unittest.mock import Mock, patch

from proxy_workbench.vpn.sharing import usage as device_usage, grants as vpn_grants, server as vpn_subscription
from proxy_workbench.base.storage import private_windows as win
from proxy_workbench.vpn.exits import VpnError


def assert_windows_private(test, path):
    """Inspect both on-disk SDDLs independently of the application's ACL parser."""
    api = win._Windows(path)
    for entry, directory in ((path.parent, True), (path, False)):
        handle = api._open(entry, directory=directory, private=True)
        try:
            sid = re.escape(api.sid)
            flags = 'OICI' if directory else ''
            test.assertRegex(win._descriptor(api.security, api.kernel, handle),
                             rf'^O:{sid}D:P(?:AI)?\(A;{flags};FA;;;{sid}\)$')
        finally:
            api.kernel.CloseHandle(handle)


@contextmanager
def public_replacement(path, *, directory):
    """Expose only an empty disposable fixture to Everyone, never the real database."""
    api = win._Windows(path)
    saved = path.with_name(path.name + '.saved')
    flags = 'OICI' if directory else ''
    text = f'O:{api.sid}D:P(A;{flags};FA;;;{api.sid})(A;{flags};FR;;;WD)'
    sd = w.LPVOID()
    if not api.security.ConvertStringSecurityDescriptorToSecurityDescriptorW(text, 1, c.byref(sd), None):
        raise c.WinError(c.get_last_error())
    try:
        path.rename(saved)
        attributes = c.byref(win._Attributes(c.sizeof(win._Attributes), sd, False))
        if directory:
            if not api.kernel.CreateDirectoryW(str(path), attributes):
                raise c.WinError(c.get_last_error())
        else:
            api.kernel.CloseHandle(api._open(path, directory=False, private=True, attributes=attributes))
        handle = api._open(path, directory=directory, private=True)
        try:
            before = win._descriptor(api.security, api.kernel, handle)
            yield
            if win._descriptor(api.security, api.kernel, handle) != before:
                raise AssertionError('Refusal must not repair or change an existing ACL')
        finally:
            api.kernel.CloseHandle(handle)
        if directory:
            path.rmdir()
        else:
            path.unlink()
        saved.rename(path)
    finally:
        api.kernel.LocalFree(sd)


class PrivateStores(unittest.TestCase):
    def test_subscription_snapshot_reports_busy_without_waiting(self):
        grants = vpn_grants.GrantStore(self.enterContext(tempfile.TemporaryDirectory()))
        with closing(sqlite3.connect(grants._path)) as writer:
            writer.execute('BEGIN EXCLUSIVE')
            with patch.object(sqlite3, 'connect', wraps=sqlite3.connect) as connect:
                with self.assertRaisesRegex(VpnError, '^busy$'):
                    vpn_subscription._profile_grants(grants, ('absent',))
                self.assertEqual(connect.call_args.kwargs['timeout'], 0)
        self.assertEqual(vpn_subscription._profile_grants(grants, ('absent',))[0], {})

    def test_create_attach_restart_and_settle(self):
        data = Path(self.enterContext(tempfile.TemporaryDirectory())) / 'nested' / 'workspace'
        for constructor in (vpn_grants.GrantStore, device_usage.DeviceUsageStore):
            with self.assertRaisesRegex(VpnError, '^not_created$'):
                constructor(data, read_only=True)
        with self.assertRaisesRegex(VpnError, '^not_created$'):
            vpn_grants.GrantStore(data, existing_only=True)
        self.assertFalse(data.parent.exists())

        grants = vpn_grants.GrantStore(data)
        meter = device_usage.DeviceUsageStore(data)
        with grants._transaction(usage=meter) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM meter.sessions').fetchone()[0], 0)
            if os.name == 'nt':
                for path in (grants._path, meter._path):
                    assert_windows_private(self, path)
                    for entry in (path.parent, path):
                        with self.assertRaises(OSError):
                            entry.rename(entry.with_name('moved'))

        meter.set_policy('dev_laptop', limit_bytes=1000, period='total', confirm=True)
        meter.start_session('dev_laptop', 'ses_resume', meter_id='local')
        meter.sample_session('ses_resume', meter_id='local', bytes_up=50, bytes_down=200)
        reader = device_usage.DeviceUsageStore(data, read_only=True)
        self.assertEqual(reader.sessions()[0]['state'], 'open')
        self.assertEqual(reader.check_access('dev_laptop')['remaining_bytes'], 750)
        device_usage.DeviceUsageStore(data).end_session(
            'ses_resume', meter_id='local', bytes_up=100, bytes_down=300)
        self.assertEqual(reader.sessions()[0]['state'], 'settled')
        self.assertEqual(reader.check_access('dev_laptop')['remaining_bytes'], 600)
        if os.name == 'nt':
            with public_replacement(meter._path, directory=False):
                with self.assertRaisesRegex(VpnError, '^unsafe_permissions$'):
                    with grants._transaction(usage=meter):
                        self.fail('Attached a ledger with a public ACL')
                with self.assertRaisesRegex(VpnError, '^unsafe_permissions$'):
                    reader.sessions()
            self.assertEqual(reader.sessions()[0]['state'], 'settled')


class WindowsApiTests(unittest.TestCase):
    """Exercise native API ordering and failure paths without a Windows host."""
    sid = 'S-1-5-21-1-2-3-1001'
    path = PureWindowsPath('C:/workspace/vpn-grants/grants.sqlite3')

    def setUp(self):
        self.directory = f'O:{self.sid}D:P(A;OICI;FA;;;{self.sid})'
        self.file = f'O:{self.sid}D:P(A;;FA;;;{self.sid})'
        self.kernel, self.security = Mock(), Mock()
        self.kernel.GetDriveTypeW.return_value = 3
        self.kernel.GetVolumeInformationW.side_effect = self.volume
        self.kernel.GetFileInformationByHandle.side_effect = self.info
        self.security.ConvertStringSecurityDescriptorToSecurityDescriptorW.side_effect = self.convert
        self.enterContext(patch.object(c, 'WinDLL', side_effect=lambda name, **_: (
            self.kernel if name == 'kernel32.dll' else self.security), create=True))
        self.last = self.enterContext(patch.object(c, 'get_last_error', return_value=2, create=True))
        self.enterContext(patch.object(win, 'current_user_sid', return_value=self.sid))
        self.acl = self.enterContext(patch.object(win, '_descriptor', side_effect=lambda sec, kernel, handle:
                                                self.directory if handle.value in (1, 2) else self.file))
        self.invalid = w.HANDLE(-1).value
        self.reparse = None
        self.links = 1
        self.volume_flags = 8
        self.created = []

    def volume(self, root, name, size, serial, count, flags, fs, length):
        flags._obj.value = self.volume_flags
        return True

    def info(self, handle, pointer):
        item = pointer._obj
        item.attributes = stat.FILE_ATTRIBUTE_DIRECTORY if handle.value in (1, 2) else 0
        if handle.value == self.reparse:
            item.attributes |= stat.FILE_ATTRIBUTE_REPARSE_POINT
        item.links = self.links
        return True

    def convert(self, text, revision, pointer, size):
        self.created.append(text)
        pointer._obj.value = len(self.created)
        return True

    def hold(self, *, create=False):
        return win.database(self.path, create=create, missing_dir='not_created', missing_file='store_unavailable')

    def test_protected_creation_and_release_on_exception(self):
        self.kernel.CreateFileW.side_effect = [1, self.invalid, 2, 3] + [self.invalid] * 3
        with self.assertRaisesRegex(RuntimeError, 'rollback'):
            with self.hold(create=True):
                self.assertEqual(self.created, [self.directory, self.file])
                mkdir = self.kernel.CreateDirectoryW.call_args.args
                self.assertEqual((mkdir[0], mkdir[1]._obj.descriptor), (str(self.path.parent), 1))
                calls = self.kernel.CreateFileW.call_args_list
                self.assertEqual(calls[3].args[3]._obj.descriptor, 2)
                self.assertEqual(calls[3].args[4], 4)
                for call in calls[:4]:
                    self.assertTrue(call.args[5] & 0x00200000)
                    self.assertFalse(call.args[2] & 4)
                self.kernel.CloseHandle.assert_not_called()
                raise RuntimeError('rollback')
        self.assertEqual([x.args[0].value for x in self.kernel.CloseHandle.call_args_list], [3, 2, 1])
        self.assertEqual(self.kernel.LocalFree.call_count, 2)

    def test_missing_and_failed_security_apis_never_fall_back_to_default_creation(self):
        self.kernel.CreateFileW.return_value = self.invalid
        with self.assertRaisesRegex(VpnError, '^not_created$'), self.hold():
            self.fail()
        self.security.ConvertStringSecurityDescriptorToSecurityDescriptorW.side_effect = OSError('private data')
        with self.assertRaisesRegex(VpnError, '^private_storage_unavailable$'), self.hold(create=True):
            self.fail()
        self.kernel.CreateDirectoryW.assert_not_called()
        self.kernel.CreateFileW.reset_mock()
        self.volume_flags = 0
        with self.assertRaisesRegex(VpnError, '^private_storage_unavailable$'), self.hold(create=True):
            self.fail()
        self.kernel.GetDriveTypeW.return_value = 4
        with self.assertRaisesRegex(VpnError, '^unsafe_path$'), self.hold(create=True):
            self.fail()
        self.kernel.CreateFileW.assert_not_called()

    def test_reparse_ancestors_file_journal_and_hardlinks_are_refused(self):
        for self.reparse, self.links in ((1, 1), (2, 1), (3, 1), (4, 1), (None, 2)):
            self.kernel.CreateFileW.side_effect = [1, 2, 3, 4]
            with self.assertRaisesRegex(VpnError, '^unsafe_path$'), self.hold():
                self.fail()
        self.kernel.CreateDirectoryW.assert_not_called()

    def test_journal_pending_deletion_must_disappear_or_pass_checks(self):
        for result in ('gone', 'denied', 'public'):
            with self.subTest(result=result), patch.object(win.time, 'sleep'):
                self.kernel.CreateFileW.side_effect = [1, 2, 3, self.invalid] + (
                    [4] if result == 'public' else [self.invalid] * 3)
                self.last.side_effect = [5, 2, 2, 2] if result == 'gone' else [5, 5, 5]
                if result == 'gone':
                    with self.hold():
                        pass
                else:
                    self.acl.side_effect = [self.directory, self.file, self.file + '(A;;FR;;;WD)']
                    code = 'unsafe_permissions' if result == 'public' else 'store_unavailable'
                    with self.assertRaisesRegex(VpnError, f'^{code}$'), self.hold():
                        self.fail()

    def test_recheck_existing_permissions_before_opening_sqlite(self):
        for self.directory, self.file in ((self.directory, 'O:BAD' + self.file), ('D:NO_ACCESS_CONTROL', '')):
            self.kernel.CreateFileW.side_effect = [1, 2, 3]
            with self.assertRaisesRegex(VpnError, '^unsafe_permissions$'), self.hold(create=True):
                self.fail()

    def test_legacy_restricted_mkdir_children_and_rejected_grants(self):
        aces = ('SY', 'BA', 'OW')
        root = f'O:{self.sid}D:P' + ''.join(f'(A;OICI;FA;;;{key})' for key in aces)
        file = f'O:{self.sid}D:AI' + ''.join(f'(A;ID;FA;;;{key})' for key in aces)
        self.assertTrue(win._private(root, self.sid, directory=True))
        self.assertTrue(win._private(file, self.sid, directory=False))
        for acl in (root.replace('D:P', 'D:'), root.replace('OICI', 'CI'), root.replace('OW', 'WD'),
                    root + '(A;OICI;FR;;;WD)', root.replace('O:' + self.sid, 'O:SY'), file, ''):
            self.assertFalse(win._private(acl, self.sid, directory=True))
        for path in ('//server/share/data', 'C:/NUL/db', 'C:/data:stream/db', 'C:/data./db', 'C:/../db'):
            self.assertFalse(win._local(PureWindowsPath(path)))

    def _configure_token(self, *, owner_sid='S-1-5-32-544', elevation=1, open_ok=True,
                         token_handle=99, owner_ok=True, owner_ptr=1234, sid_ok=True, elevation_ok=True):
        def open_token(process, access, pointer):
            if open_ok:
                pointer._obj.value = token_handle
            return open_ok

        def token_info(token, info_class, buffer, length, size):
            if info_class == 4:
                if not owner_ok:
                    return False
                w.LPVOID.from_buffer(buffer).value = owner_ptr
                return True
            if info_class == 20:
                if not elevation_ok:
                    return False
                buffer._obj.value = elevation
                return True
            return False

        def sid_to_string(ptr, out):
            if not sid_ok:
                return False
            out._obj.value = owner_sid
            return True

        self.security.OpenProcessToken.side_effect = open_token
        self.security.GetTokenInformation.side_effect = token_info
        self.security.ConvertSidToStringSidW.side_effect = sid_to_string

    def test_elevated_admin_auxiliary_matcher_is_exact(self):
        exact = f'O:BAD:(A;;FA;;;{self.sid})'
        self.assertTrue(win._elevated_admin_auxiliary(
            exact, self.sid, directory=False, auxiliary=True, staged=False))
        for kwargs in (
            dict(directory=False, auxiliary=False, staged=False),
            dict(directory=True, auxiliary=True, staged=False),
            dict(directory=False, auxiliary=True, staged=True),
        ):
            self.assertFalse(win._elevated_admin_auxiliary(exact, self.sid, **kwargs))
        for sid in ('', None):
            self.assertFalse(win._elevated_admin_auxiliary(
                exact, sid, directory=False, auxiliary=True, staged=False))
        for acl in (
            exact + '(A;;FR;;;WD)',
            exact + '(A;;FA;;;SY)',
            exact + '(A;;FA;;;BA)',
            exact.replace('D:', 'D:P'),
            exact.replace('D:', 'D:AI'),
            exact.replace('D:', 'D:PAI'),
            exact.replace('(A;;FA;;;', '(A;ID;FA;;;'),
            exact.replace('(A;;FA;;;', '(A;;FR;;;'),
            exact.replace('O:BA', 'O:SY'),
            exact.replace('O:BA', f'O:{self.sid}'),
            'O:BAD:(A;;FA;;;BA)',
            'O:BAD:(A;;FA;;;S-1-5-21-1-2-3-9999)',
            '',
            None,
        ):
            self.assertFalse(win._elevated_admin_auxiliary(
                acl, self.sid, directory=False, auxiliary=True, staged=False))

    def test_elevated_admin_token_checks_owner_elevation_and_fails_closed(self):
        self._configure_token()
        self.assertTrue(win._elevated_admin_token(self.kernel, self.security))
        self.kernel.LocalFree.assert_called_once()
        self.kernel.CloseHandle.assert_called_once()
        self.assertEqual(self.kernel.CloseHandle.call_args.args[0].value, 99)

        cases = (
            dict(owner_sid='S-1-5-32-545'),
            dict(owner_sid=self.sid),
            dict(elevation=0),
            dict(elevation=2),
            dict(open_ok=False),
            dict(token_handle=0),
            dict(token_handle=self.invalid),
            dict(owner_ok=False),
            dict(owner_ptr=0),
            dict(sid_ok=False),
            dict(elevation_ok=False),
        )
        for index, options in enumerate(cases):
            with self.subTest(case=index, options=options):
                self.kernel.reset_mock()
                self.security.reset_mock()
                self._configure_token(**options)
                self.assertFalse(win._elevated_admin_token(self.kernel, self.security))
                if options.get('open_ok', True) and options.get('token_handle', 99) not in (0, self.invalid):
                    self.kernel.CloseHandle.assert_called_once()
                else:
                    self.kernel.CloseHandle.assert_not_called()

        self.kernel.reset_mock()
        self.security.reset_mock()
        self._configure_token()
        self.security.GetTokenInformation.side_effect = OSError('token error')
        self.assertFalse(win._elevated_admin_token(self.kernel, self.security))
        self.kernel.CloseHandle.assert_called_once()

    def test_elevated_admin_auxiliary_sqlite_open_scope(self):
        admin_acl = f'O:BAD:(A;;FA;;;{self.sid})'
        self._configure_token(owner_sid='S-1-5-32-544', elevation=1)
        self.kernel.CreateFileW.side_effect = [1, 2, 3, 4, self.invalid, self.invalid]
        self.acl.side_effect = [self.directory, self.file, admin_acl]
        with self.hold():
            pass
        self.security.OpenProcessToken.assert_called_once()

        for case, token_opts, acls in (
            ('not_elevated', dict(elevation=0), [self.directory, self.file, admin_acl]),
            ('wrong_token_owner', dict(owner_sid=self.sid), [self.directory, self.file, admin_acl]),
            ('extra_ace_on_journal', dict(), [self.directory, self.file, admin_acl + '(A;;FR;;;WD)']),
            ('main_file', dict(), [self.directory, admin_acl]),
            ('directory', dict(), [admin_acl]),
        ):
            with self.subTest(case=case):
                self.security.OpenProcessToken.reset_mock()
                self._configure_token(**token_opts)
                self.kernel.CreateFileW.side_effect = [1, 2, 3, 4, self.invalid, self.invalid]
                self.acl.side_effect = acls
                with self.assertRaisesRegex(VpnError, '^unsafe_permissions$'), self.hold():
                    self.fail()
                if case in ('extra_ace_on_journal', 'main_file', 'directory'):
                    self.security.OpenProcessToken.assert_not_called()

        self.security.OpenProcessToken.reset_mock()
        self._configure_token()
        self.acl.side_effect = [admin_acl]
        with self.assertRaisesRegex(VpnError, '^unsafe_permissions$'):
            win._Windows(self.path)._inspect(w.HANDLE(4), directory=False, private=True, staged=True)
        self.security.OpenProcessToken.assert_not_called()
