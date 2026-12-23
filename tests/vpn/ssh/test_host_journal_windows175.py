"""Public saved-host CLI on simulated Win32 storage. No SSH, keys or host settings."""
from contextlib import ExitStack, contextmanager, redirect_stdout
import base64
import ctypes as c
from ctypes import wintypes as w
import hashlib
import io
import json
import os
from pathlib import Path, PureWindowsPath
import shlex
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from proxy_workbench import __main__
from proxy_workbench.base.storage import private_windows as storage
from proxy_workbench.vpn.ssh import host as ssh_host, host_worker as ssh_host_worker
from proxy_workbench.vpn.ssh import (
    host_journal_windows as win, port as ssh_port, port_panel as ssh_port_panel, port_saved as ssh_port_saved,
    port_windows as ssh_port_windows,
)
from proxy_workbench.vpn.exits import VpnError
from tests.vpn.ssh import test_host232, test_host_journal174 as local, test_sshdesktop198
from tests.vpn.sharing import test_privatewin322 as private
from tests.support.offline_guard import offline_network


class Files:
    """Track handles, names and file IDs separately, including rename and close."""
    parent = PureWindowsPath('C:/Owner/Data')
    journal = parent / 'ssh-host-demo.json'
    lock = journal.with_suffix('.lock')

    def __init__(self, case):
        self.api = private.WindowsApiTests()
        case.addCleanup(self.api.doCleanups)
        self.api.setUp()
        self.case = case
        self.kernel = self.api.kernel
        self.kernel.CreateFileW.side_effect = self.open
        self.kernel.CloseHandle.side_effect = lambda handle: self.opened.pop(handle.value)
        self.kernel.GetFileInformationByHandle.side_effect = self.info
        self.kernel.GetFileType.return_value = 1
        self.kernel.ReadFile.side_effect = self.read
        self.kernel.WriteFile.side_effect = self.write
        self.kernel.SetFileInformationByHandle.side_effect = self.commit
        self.ntdll = Mock()
        self.ntdll.NtSetInformationFile.side_effect = self.nt_rename
        self.nt_status = -1073741771  # STATUS_OBJECT_NAME_COLLISION
        self.io_status = 0
        case.enterContext(patch.object(c, 'WinDLL', side_effect=self.dll, create=True))
        self.files, self.ids, self.opened = {}, {}, {}
        self.next = 2
        self.busy = False
        self.bad_link = self.fail_at = None
        self.commits = 0

    def dll(self, name, **kwargs):
        if name == 'ntdll.dll':
            self.case.assertEqual(kwargs.get('winmode'), 0x800)
            return self.ntdll
        return self.kernel if name == 'kernel32.dll' else self.api.security

    def open(self, raw, access, share, attrs, disposition, flags, template):
        path = PureWindowsPath(raw)
        self.case.assertTrue(flags & 0x00200000)
        self.case.assertFalse(share & 4)
        if path in (self.parent.parent, self.parent):
            handle = 1 if path == self.parent.parent else 2
        else:
            self.case.assertEqual(path.parent, self.parent)
            self.next += 1
            handle = self.next
            if disposition == 3:
                self.case.assertEqual((attrs, share), (None, 1))
                if path not in self.files:
                    self.api.last.return_value = 2
                    return self.api.invalid
            else:
                self.case.assertEqual(share, 0)
                self.case.assertEqual(self.api.created[attrs._obj.descriptor - 1], self.api.file)
                self.case.assertFalse(attrs._obj.inherit)
                if path == self.lock:
                    self.case.assertEqual(disposition, 4)
                    if self.busy or self.lock in self.opened.values():
                        self.api.last.return_value = 32
                        return self.api.invalid
                else:
                    self.case.assertEqual(disposition, 1)
                    self.case.assertTrue(access & 0x10000)
                    self.case.assertNotIn(path, self.files)
                self.files.setdefault(path, b'')
                self.ids.setdefault(path, handle)
        self.case.assertNotIn(handle, self.opened)
        self.opened[handle] = path
        return handle

    def info(self, handle, pointer):
        path = self.opened[handle.value]
        self.api.info(handle, pointer)
        info = pointer._obj
        info.low = self.ids.get(path, handle.value)
        info.size_low = len(self.files.get(path, b''))
        if path == self.bad_link:
            info.attributes |= stat.FILE_ATTRIBUTE_REPARSE_POINT
        return True

    def read(self, handle, buffer, length, count, overlapped):
        data = self.files[self.opened[handle.value]][:length]
        buffer[:len(data)] = data
        count._obj.value = len(data)
        return True

    def write(self, handle, content, length, count, overlapped):
        path = self.opened[handle.value]
        self.case.assertEqual(path.suffix, '.tmp')
        self.case.assertIn(self.lock, self.opened.values())
        self.files[path] = content
        count._obj.value = length
        return True

    def commit(self, handle, action, pointer, size):
        source = self.opened[handle.value]
        self.case.assertEqual(source.suffix, '.tmp')
        self.case.assertEqual(action, 4)  # FileDispositionInfo on our staging handle
        del self.files[source], self.ids[source]
        return True

    def nt_rename(self, handle, status_ptr, pointer, size, info_class):
        self.case.assertEqual(info_class, 10)
        self.case.assertEqual(self.ntdll.NtSetInformationFile.argtypes,
                              [w.HANDLE, c.POINTER(win._IoStatus), c.c_void_p, w.ULONG, w.ULONG])
        self.case.assertIs(self.ntdll.NtSetInformationFile.restype, c.c_int32)
        source = self.opened[handle.value]
        self.case.assertEqual(source.parent, self.parent)
        self.case.assertEqual(source.suffix, '.tmp')
        self.case.assertIn(self.parent, self.opened.values())
        status = status_ptr._obj
        self.case.assertEqual(c.sizeof(status), c.sizeof(c.c_void_p) * 2)
        self.case.assertEqual(status.status, 0)
        self.case.assertEqual(status.information, 0)
        rename = pointer._obj
        self.case.assertIsNone(rename.root)
        offset = 20 if c.sizeof(c.c_void_p) == 8 else 12
        self.case.assertGreaterEqual(size, offset + rename.length + 2)
        name = c.string_at(c.addressof(rename) + offset, rename.length).decode('utf-16-le')
        self.case.assertEqual(name, self.journal.name)
        self.case.assertNotIn('\\', name)
        self.case.assertNotIn('/', name)
        self.case.assertNotIn(':', name)
        relative = PureWindowsPath(name)
        self.case.assertEqual(relative.parts, (self.journal.name,))
        target = source.parent / relative
        self.case.assertEqual(target, self.journal)
        self.case.assertEqual(bool(rename.replace), target in self.files)
        self.case.assertNotIn(target, self.opened.values())
        self.commits += 1
        if self.commits == self.fail_at:
            status.status = self.nt_status
            return self.nt_status
        if self.io_status:
            status.status = self.io_status
            return 0
        self.files[target] = self.files[source]
        self.ids[target] = self.ids[source]
        self.opened[handle.value] = target
        del self.files[source], self.ids[source]
        return 0


@unittest.skipIf(os.name == 'nt' and sys.version_info < (3, 13), 'Windows host output requires Python 3.13+')
class WindowsCli(unittest.TestCase):
    cli = local.HostJournal.cli
    approve = local.HostJournal.approve
    process = local.HostJournal.process
    response = local.HostJournal.response
    review = local.HostJournal.review
    report = local.HostJournal.report

    @contextmanager
    def windows(self):
        with ExitStack() as stack, test_sshdesktop198._windows(self.root) as session:
            session.sid = self.sid
            session.stack = stack
            yield session

    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.root = self.base / '.proxy-workbench-ssh'
        folder = self.root / 'files'
        folder.mkdir(parents=True)
        self.identity = folder / 'identity'
        self.identity.write_bytes(b'-----BEGIN OPENSSH PRIVATE KEY-----\nfixture\n-----END OPENSSH PRIVATE KEY-----')
        self.host = folder / 'host.pub'
        self.host.write_bytes(b'[93.184.216.34]:2222 ssh-ed25519 ' + base64.b64encode(ssh_port._PREFIX + bytes(32)))
        profile = folder / 'profile.json'
        profile.write_text(json.dumps(dict(server='93.184.216.34', ssh_port=2222, user='test', seconds=60,
                                           allow='service.example.test=93.184.216.35:443')))
        for path in folder.iterdir():
            path.chmod(0o600)
        self.model = Files(self)
        self.sid = self.model.api.sid
        self.kernel = self.model.kernel
        self.bookmarks = ssh_port_saved.Bookmarks(self.base)
        with self.windows() as session:
            self.bookmarks.save('files', ssh_port_saved.binding(*ssh_port_panel._read('files', windows=session)))
        archive = b'non-executable'
        self.archive = self.base / 'release.tar.gz'
        self.archive.write_bytes(archive)
        self.enterContext(patch.object(ssh_host_worker, 'ARCHIVES',
                                       {'arm64': (len(archive), hashlib.sha256(archive).hexdigest())}))
        self.enterContext(patch.object(ssh_host, 'sys', SimpleNamespace(platform='win32')))
        self.enterContext(patch.object(ssh_port_windows, 'session', self.windows))
        self.enterContext(patch.object(ssh_port_windows, '_own_children'))
        self.enterContext(patch.object(ssh_port_windows, '_path',
                                       lambda raw: PureWindowsPath('C:/Keys') / Path(raw).name))
        original = win._path
        self.enterContext(patch.object(win, '_path', lambda raw: original(
            str(self.model.parent) if raw == str(self.base) else raw)))
        self.spawn = self.enterContext(patch.object(ssh_host.asyncio, 'create_subprocess_exec',
                                                   side_effect=AssertionError('unexpected process')))
        self.args = self.launch = ['ssh-port', 'host', '--saved', 'files', *test_host232.extra(self.base),
                                   '--journal', 'demo']
        self.check = [*self.args[:4], '--data', str(self.base), '--check-journal', 'demo']
        self.addCleanup(self.assertEqual, self.model.opened, {})

    def lost(self):
        self.args = self.launch
        approval = self.approve()
        proc = self.process()
        proc.stdout.readline.side_effect = [b'']
        proc.wait.return_value = 255

        async def disconnect(*command, **kwargs):
            self.assertIn(self.model.lock, self.model.opened.values())
            self.assertEqual(json.loads(self.model.files[self.model.journal])['entries'][-1][1], 'unconfirmed')
            return proc

        self.spawn.side_effect = disconnect
        self.assertEqual(self.cli(*approval, expected=2)['code'], 'cleanup_unconfirmed')
        settings = json.loads(proc.stdin.write.call_args_list[0].args[0])
        self.session = settings['session']
        data = self.model.files[self.model.journal].decode()
        self.assertIn(self.session, data)
        for key in ('server', 'site', 'destination', 'path', 'quic', 'tcp', 'authority', 'body'):
            self.assertNotIn(settings[key], data)
        self.spawn.reset_mock()
        self.spawn.side_effect = AssertionError('unexpected SSH')
        self.args = self.check
        return self.session

    def test_disconnect_then_offline_review_and_only_a_read_only_check(self):
        original = self.bookmarks.path.read_bytes()
        self.assertEqual(self.cli()['journal_row'], 1)
        self.assertFalse(self.model.files)
        self.args = self.check
        self.assertEqual(self.cli(expected=2)['code'], 'journal_missing')
        self.lost()
        self.archive.unlink()
        self.assertEqual(self.model.opened, {})
        approval = self.review(1)
        self.assertEqual(self.cli(*approval[1:], expected=2)['code'], 'confirmation_required')
        self.spawn.assert_not_called()
        proc = self.response()
        self.assertTrue(self.report(approval, 0)['cleanup_confirmed'])
        proc.stdin.write.assert_called_once_with(self.session.encode())
        self.assertEqual(shlex.split(self.spawn.call_args.args[-1]),
                         ['exec', '/usr/bin/python3', '-I', '-B', '-u', '-c', ssh_host_worker.CHECK_CLOSURE])
        self.review()
        self.assertEqual(self.cli(*approval, expected=2)['code'], 'review_changed')
        self.spawn.assert_called_once()
        self.assertEqual(self.kernel.FlushFileBuffers.call_count, 3)
        self.assertEqual(self.model.files.keys(), {self.model.journal, self.model.lock})
        self.assertEqual(self.bookmarks.path.read_bytes(), original)

    def test_normal_shutdown_marks_receipt_closed_offline(self):
        self.process()
        with patch.object(ssh_host, '_check_subscription'), redirect_stdout(io.StringIO()):
            self.assertEqual(__main__.main([*self.args, *self.approve()]), 0)
        self.review()
        self.spawn.assert_called_once()

    def test_partial_status_commit_failure_resumes_only_last_row(self):
        first = self.lost()
        self.lost()
        approval = self.review(1, 2)
        self.model.fail_at = self.model.commits + 3  # consume approval, commit first, fail second
        self.spawn.side_effect = [self.response(line=f'closed {first}\n'.encode()), self.response()]
        self.assertEqual(self.cli(*approval, expected=2)['code'], 'ssh_storage')
        self.assertEqual(self.cli(*approval, expected=2)['code'], 'review_changed')
        self.assertEqual(self.model.files.keys(), {self.model.journal, self.model.lock})
        self.response()
        self.report(self.review(2), 0)
        self.review()
        self.assertEqual(self.spawn.call_count, 3)

    def test_invalid_or_unavailable_storage_never_starts_ssh(self):
        for raw in (r'\\server\share', r'C:\Owner\..\data', 'C:relative', 'C:/bad./data', 'C:/data:stream'):
            self.assertEqual(self.cli('--data', raw, expected=2)['code'], 'unsafe_path')
        self.args = [*self.check[:4], *self.check[-2:]]
        with patch.dict(os.environ, PROXY_WORKBENCH_DATA=r'\\server\share'), patch.object(
                ssh_host.paths, 'default_data', side_effect=AssertionError('resolved remote path')):
            self.assertEqual(self.cli(expected=2)['code'], 'unsafe_path')
        self.args = self.launch
        self.model.api.volume_flags = 0
        self.assertEqual(self.cli(expected=2)['code'], 'private_storage_unavailable')
        self.model.api.volume_flags = 8
        self.kernel.GetDriveTypeW.return_value = 4
        self.assertEqual(self.cli(expected=2)['code'], 'unsafe_path')
        self.kernel.GetDriveTypeW.return_value = 3
        self.sid += '-2'
        self.assertEqual(self.cli(expected=2)['code'], 'ordinary_user_required')
        self.kernel.CreateFileW.assert_not_called()
        self.sid = self.model.api.sid
        with patch.object(c, 'WinDLL', side_effect=AttributeError('unavailable')):
            self.assertEqual(self.cli(expected=2)['code'], 'private_storage_unavailable')
        self.model.api.directory += '(A;OICI;FR;;;WD)'
        self.assertEqual(self.cli(expected=2)['code'], 'unsafe_permissions')
        self.assertFalse(self.model.files)
        self.spawn.assert_not_called()

    def test_unprotected_lock_or_journal_forgery_or_replacement_invalidates_review(self):
        self.lost()
        approval = self.review(1)
        model = self.model
        for model.bad_link in (model.parent.parent, model.parent, model.lock, model.journal):
            self.assertEqual(self.cli(*approval, expected=2)['code'], 'unsafe_path')
        model.bad_link = None
        model.api.links = 2
        self.assertEqual(self.cli(expected=2)['code'], 'unsafe_path')
        model.api.links = 1
        with patch.object(model.api, 'file', model.api.file + '(A;;FR;;;WD)'):
            self.assertEqual(self.cli(expected=2)['code'], 'unsafe_permissions')
        model.ids[model.journal] += 1
        self.assertEqual(self.cli(*approval, expected=2)['code'], 'review_changed')
        model.files[model.journal] = model.files[model.journal].replace(b'unconfirmed', b'closed')
        self.assertEqual(self.cli(expected=2)['code'], 'journal_changed')
        model.files[model.journal] = b' ' * 65537
        self.assertEqual(self.cli(expected=2)['code'], 'ssh_storage')
        self.spawn.assert_not_called()

    def test_busy_or_failed_write_preserves_old_snapshot_and_never_starts(self):
        self.lost()
        self.args = self.launch
        original = self.model.files.copy()
        approval = self.approve()
        self.model.busy = True
        self.assertEqual(self.cli(*approval, expected=2)['code'], 'journal_busy')
        self.model.busy = False
        for operation in ('WriteFile', 'FlushFileBuffers', 'SetFilePointerEx'):
            with patch.object(self.kernel, operation, return_value=False):
                self.assertEqual(self.cli(*approval, expected=2)['code'], 'ssh_storage')
            self.assertEqual(self.model.files, original)
        self.model.fail_at = self.model.commits + 1
        self.assertEqual(self.cli(*approval, expected=2)['code'], 'ssh_storage')
        self.assertEqual(self.model.files, original)
        self.model.fail_at = None
        self.model.io_status = -1073741771
        self.assertEqual(self.cli(*approval, expected=2)['code'], 'ssh_storage')
        self.assertEqual(self.model.files, original)
        self.model.io_status = 0
        nt_set_info = self.model.ntdll.NtSetInformationFile
        del self.model.ntdll.NtSetInformationFile
        try:
            self.assertEqual(self.cli(*approval, expected=2)['code'], 'private_storage_unavailable')
        finally:
            self.model.ntdll.NtSetInformationFile = nt_set_info
        self.assertEqual(self.model.files, original)
        del self.kernel.SetFileInformationByHandle
        self.assertEqual(self.cli(*approval, expected=2)['code'], 'private_storage_unavailable')
        self.assertEqual(self.model.files, original)
        self.review(1)
        self.spawn.assert_not_called()

    def test_archive_review_compares_path_timestamps_with_path_timestamps(self):
        read = ssh_host.vpn_distribution._read

        @contextmanager
        def by_handle(path, **kwargs):
            with read(path, **kwargs) as (stream, info):
                snapshot = SimpleNamespace(**{key: getattr(info, key) for key in dir(info) if key.startswith('st_')})
                snapshot.st_ctime_ns += 1000  # handle change time vs pathname creation time
                yield stream, snapshot

        with patch.object(ssh_host.vpn_distribution, '_read', by_handle):
            approval = self.approve()
            replacement = self.base / 'new.tar.gz'
            replacement.write_bytes(self.archive.read_bytes())
            replacement.replace(self.archive)
            self.assertEqual(self.cli(*approval, expected=2)['code'], 'review_changed')
        self.spawn.assert_not_called()

    def test_equal_length_change_after_opening_inspection_sends_no_session(self):
        self.lost()
        approval = self.review(1)
        proc = self.response()

        async def edit(*args, **kwargs):
            files, path = self.model.files, self.model.journal
            files[path] = files[path].replace(b'unconfirmed', b'UNCONFIRMED')
            return proc

        self.spawn.side_effect = edit
        self.assertEqual(self.cli(*approval, expected=2)['code'], 'review_changed')
        proc.stdin.write.assert_not_called()
        self.assertIn(b'UNCONFIRMED', self.model.files[self.model.journal])

    def test_reject_unprotected_lock_and_staging_handle_before_writing(self):
        approval = self.approve()
        model = self.model
        for suffix in ('.lock', '.tmp'):
            def acl(security, kernel, handle):
                path = model.opened[handle.value]
                return (model.api.directory if handle.value in (1, 2)
                        else model.api.file + ('(A;;FR;;;WD)' if path.suffix == suffix else ''))

            model.api.acl.side_effect = acl
            self.assertEqual(self.cli(*approval, expected=2)['code'], 'unsafe_permissions')
            self.assertEqual(model.files, {model.lock: b''})
        self.kernel.WriteFile.assert_not_called()
        self.spawn.assert_not_called()


@unittest.skipUnless(os.name == 'nt', 'requires Windows file handles and ACLs')
class NativeStorage(unittest.TestCase):
    def test_rename_reopen_lock_and_acl(self):
        data = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve() / 'Journal'
        api = storage._Windows(data)
        api._mkdir(data)
        profile = SimpleNamespace(sid=api.sid, stack=self.enterContext(ExitStack()))
        journal = win.WindowsJournal(data, 'demo', 'files', profile)
        session = 'a' * 32

        def receipt(value):
            return f'hc1.{value}.' + 'b' * 64

        journal.load(bytes(32), receipt, False)
        with journal.exclusive():
            journal.reserve(receipt(session))
            other = win.WindowsJournal(data, 'demo', 'files', profile)
            with self.assertRaisesRegex(VpnError, '^journal_busy$'), other.exclusive():
                self.fail('accepted a concurrent writer')
        other.load(bytes(32), receipt, True)
        with other.exclusive():
            other.close_row(1)
        for path in (data / 'ssh-host-demo.json', data / 'ssh-host-demo.lock'):
            private.assert_windows_private(self, path)
        reopened = win.WindowsJournal(data, 'demo', 'files', profile)
        reopened.load(bytes(32), receipt, True)
        self.assertEqual(reopened.rows(), [dict(row=1, session=session, state='closed')])
        with private.public_replacement(data / 'ssh-host-demo.json', directory=False):
            with self.assertRaisesRegex(VpnError, '^unsafe_permissions$'):
                win.WindowsJournal(data, 'demo', 'files', profile)
