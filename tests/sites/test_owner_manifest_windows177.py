"""Portable owner-har manifests through the ordinary CLI, without sockets."""
from contextlib import ExitStack, contextmanager
import ctypes as c
from ctypes import wintypes as w
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx

from proxy_workbench.sites import owner_fetch_cli as cli, owner_manifest_windows as win
from proxy_workbench.base.storage import private_windows as storage
from tests.vpn.ssh import test_host_journal_windows175 as journal
from tests.sites import test_owner_manifest176 as posix
from tests.vpn.sharing import test_privatewin322 as private
from tests.sites.test_archive232 import diagnostic
from tests.sites.test_har234 import digest
from tests.sites.test_har240 import PLAIN, selection


class _Series:
    create = posix.SavedSeries.create
    reopen = posix.SavedSeries.reopen
    invoke = posix.SavedSeries.invoke

    def prepare(self, home):
        self.home = home
        self.file = home / 'PRIVATE-series.json'
        self.data = selection()
        for target in ('socket.getaddrinfo', 'socket.socket.connect', 'socket.socket.bind',
                       'proxy_workbench.sites.owner_fetch_cli._header_token', 'proxy_workbench.sites.owner_fetch_cli._post',
                       'proxy_workbench.sites.web_bot_keys.load'):
            self.enterContext(patch(target, side_effect=AssertionError(target)))
        self.rows = [self.store('Z.har', self.data), self.store('outage.har', diagnostic(2, 503)),
                     self.store('a.har', selection(PLAIN, plain=True))]

    def store(self, name, data):
        if 'log' in data:
            raw, fmt, pin = json.dumps(data), 'diagnostic', '-'
        else:
            raw = data['har']
            fmt = 'text' if 'text_sha256' in data else 'json'
            pin = data.get('text_sha256') or data['fixture_sha256']
        path = self.home / name
        self.write(path, raw.encode())
        return path, digest(raw), fmt, pin


class _Files(journal.Files):
    """Reuse the project's fixed-drive, handle, ACL and no-replace rename model."""
    journal = journal.Files.parent / 'PRIVATE-series.json'

    def __init__(self, case):
        super().__init__(case)
        self.ntdll = Mock()
        self.ntdll.NtSetInformationFile.side_effect = self.nt_rename
        self.nt_status = -1073741771  # STATUS_OBJECT_NAME_COLLISION
        self.io_status = 0
        case.enterContext(patch.object(c, 'WinDLL', side_effect=self.dll, create=True))
        self.kernel.GetFinalPathNameByHandleW.side_effect = self.final_name

    def dll(self, name, **kwargs):
        if name == 'ntdll.dll':
            self.case.assertEqual(kwargs.get('winmode'), 0x800)
            return self.ntdll
        return self.kernel if name == 'kernel32.dll' else self.api.security

    def final_name(self, handle, buf, size, flags):
        path = self.opened[handle.value]
        buf.value = '\\\\?\\' + str(next(key for key in self.files if key == path))
        return len(buf.value)

    @contextmanager
    def scandir(self, folder):
        self.case.assertEqual(folder, self.parent)
        self.case.assertIn(folder, self.opened.values())
        yield reversed(self.files)

    def write(self, handle, content, length, count, overlapped):
        path = self.opened[handle.value]
        self.case.assertEqual(path.suffix, '.tmp')
        self.files[path] = content
        count._obj.value = length
        return True

    def commit(self, handle, action, pointer, size):
        self.case.assertEqual(action, 4)
        return super().commit(handle, action, pointer, size)

    def nt_rename(self, handle, status_ptr, pointer, size, info_class):
        self.case.assertEqual(info_class, 10)
        self.case.assertEqual(self.ntdll.NtSetInformationFile.argtypes,
                              [w.HANDLE, c.POINTER(journal.win._IoStatus), c.c_void_p, w.ULONG, w.ULONG])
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
        self.case.assertFalse(rename.replace)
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
        if target in self.files:
            status.status = self.nt_status
            return self.nt_status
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


class SimulatedWindows(_Series, unittest.TestCase):
    def setUp(self):
        self.disk = _Files(self)
        self.kernel = self.disk.kernel
        self.api = self.disk.api
        self.files = self.disk.files
        self.addCleanup(self.assertEqual, self.disk.opened, {})
        self.enterContext(patch.object(cli, 'os', SimpleNamespace(name='nt', scandir=self.disk.scandir)))
        self.enterContext(patch.object(win, 'os', SimpleNamespace(getcwd=lambda: str(self.home), urandom=os.urandom)))
        self.prepare(self.disk.parent)

    def write(self, path, data):
        self.files[path] = data
        self.disk.ids[path] = 100 + len(self.files)

    def save(self):
        return self.invoke(0, *self.create())['manifest_sha256']

    def test_exact_bytes_order_exclusive_publish_and_pinned_replay(self):
        self.write(self.home / 'unused.har', b'PRIVATE')
        rows = [(path.name, *rest) for path, *rest in self.rows]
        with patch.object(httpx, 'MockTransport') as build:
            info = self.invoke(0, *self.create(rows, self.file.name))
            build.assert_not_called()
        raw = self.files[self.file]
        expected = dict(schema=1, kind='owner_replay_manifest', entries=[
            dict(name_sha256=digest(name), har_sha256=sha, format=fmt, body_sha256=pin)
            for name, sha, fmt, pin in rows])
        self.assertEqual(raw, (json.dumps(expected, separators=(',', ':')) + '\n').encode())
        approved = hashlib.sha256(raw).hexdigest()
        self.assertEqual(info, dict(kind='owner_replay_manifest', entries=3, manifest_sha256=approved))
        before = self.files.copy()
        self.invoke(2, *self.create(list(reversed(rows))))
        replay = cli.series._replay_all

        def pinned(replies):
            self.assertCountEqual(self.disk.opened.values(),
                                  [self.home.parent, self.home, self.file, *(row[0] for row in self.rows)])
            return replay(replies)

        with patch.object(cli.series, '_replay_all', pinned):
            report = self.invoke(0, *self.reopen(approved, '.\\' + self.file.name))
        self.assertEqual([x['change'] for x in report['entries']], ['initial', 'failed', 'recovered'])
        self.assertEqual(before, self.files)
        self.assertEqual(self.disk.ntdll.NtSetInformationFile.call_count, 2)
        self.assertEqual([call.args[1] for call in self.kernel.SetFileInformationByHandle.call_args_list], [4])
        self.assertEqual(self.api.created, [self.api.file, self.api.file])
        for call in self.kernel.CreateFileW.call_args_list:
            self.assertFalse(call.args[2] & 6)
        self.kernel.CreateDirectoryW.assert_not_called()

    @unittest.skipUnless(os.name == 'posix' and hasattr(os, 'O_NOFOLLOW'), 'POSIX compatibility')
    def test_posix_and_windows_approve_identical_bytes_and_report(self):
        approved = self.save()
        expected = self.invoke(0, *self.reopen(approved))
        other = Path(self.enterContext(tempfile.TemporaryDirectory()))
        rows = []
        for source, *rest in self.rows:
            path = other / source.name
            path.write_bytes(self.files[source])
            path.chmod(0o600)
            rows.append((path, *rest))
        target = other / self.file.name
        with patch.object(cli, 'os', os):
            self.assertEqual(self.invoke(0, *self.create(rows, target))['manifest_sha256'], approved)
            self.assertEqual(target.read_bytes(), self.files[self.file])
            self.assertEqual(self.invoke(0, *self.reopen(approved, target)), expected)
            replay = cli.series._replay_all

            def changed(replies):
                result = replay(replies)
                rows[-1][0].write_bytes(b'changed')
                return result

            with patch.object(cli.series, '_replay_all', changed):
                self.invoke(2, *self.reopen(approved, target))

    def test_limits_and_unapproved_changes_never_reach_the_mock(self):
        rows = [self.store(str(i) + '.har', selection(wait=i)) for i in range(1, 34)]
        self.invoke(2, *self.create(rows[:1]))
        self.invoke(2, *self.create(rows))
        for count in (2, 32):
            approved = self.invoke(0, *self.create(rows[:count]))['manifest_sha256']
            self.assertEqual(len(self.invoke(0, *self.reopen(approved))['entries']), count)
            del self.files[self.file]
        approved = self.save()
        with patch.object(httpx, 'MockTransport') as build:
            with patch.object(cli.os, 'scandir', side_effect=AssertionError):
                self.invoke(2, *self.reopen('0' * 64))
                self.files[self.file] += b' '
                self.invoke(2, *self.reopen(approved))
                self.files[self.file] = self.files[self.file][:-1]
            for path, *_ in self.rows:
                raw = self.files.pop(path)
                self.invoke(2, *self.reopen(approved))
                for altered in (b'', b'x' + raw[1:], raw + b' ' * 4096):
                    self.files[path] = altered
                    self.invoke(2, *self.reopen(approved))
                self.files[path] = raw
            last = self.rows[-1][0]
            self.files[self.home / 'A.har'] = self.files.pop(last)
            self.invoke(2, *self.reopen(approved))
            build.assert_not_called()

    def test_paths_permissions_and_links(self):
        for name in ('//server/share/data/file.json', 'C:relative.json', 'C:/file.json', 'C:/folder./file.json',
                     'C:/bad:alternate/file.json', 'C:/NUL/file.json', 'CON.json', 'folder/file.json/',
                     'C:/owner/../file.json', 'https://owner.invalid/file.json', '%USERPROFILE%/file.json'):
            self.invoke(2, *self.create(path=name))
        first, _, last = self.rows
        for name in ('C:/elsewhere/a.har', 'C:relative.har', 'NUL.har', 'a:stream.har', '../a.har', r'\a.har'):
            self.invoke(2, *self.create([first, (name, *last[1:])]))
        with patch.object(self.kernel, 'GetDriveTypeW', return_value=4):
            self.invoke(2, *self.create())
        with patch.object(self.api, 'volume_flags', 0):
            self.invoke(2, *self.create())
        self.kernel.CreateFileW.assert_not_called()
        approved = self.save()
        with patch.object(httpx, 'MockTransport') as build:
            for field in ('directory', 'file'):
                acl = getattr(self.api, field)
                for bad in (acl.replace('D:P', 'D:'), acl.replace('O:' + self.api.sid, 'O:SY'),
                            acl + '(A;;FR;;;WD)'):
                    with patch.object(self.api, field, bad):
                        self.invoke(2, *self.reopen(approved))
            with patch.object(self.api, 'links', 2):
                self.invoke(2, *self.reopen(approved))
            for path in (self.home.parent, self.home, self.file, last[0]):
                with patch.object(self.disk, 'bad_link', path):
                    self.invoke(2, *self.reopen(approved))
            with patch.object(self.kernel, 'GetFileType', return_value=3):
                self.invoke(2, *self.reopen(approved))
            with patch.object(self.kernel, 'GetFinalPathNameByHandleW', return_value=0):
                self.invoke(2, *self.reopen(approved))
            build.assert_not_called()

    def test_exact_name_after_enumeration_and_position_binding(self):
        approved = self.save()
        last = self.rows[-1][0]

        @contextmanager
        def changed_case(folder):
            yield list(self.files)
            # A Win32 open by the old spelling can still succeed.
            self.files[folder / 'A.har'] = self.files.pop(last)

        with patch.object(httpx, 'MockTransport') as build:
            doc = json.loads(self.files[self.file])
            doc['entries'].reverse()
            with patch.dict(self.files, {self.file: json.dumps(doc).encode()}):
                self.invoke(2, *self.reopen(approved))
            doc['entries'][0]['body_sha256'] = self.rows[0][-1]
            altered = json.dumps(doc)
            with patch.dict(self.files, {self.file: altered.encode()}):
                self.invoke(2, *self.reopen(digest(altered)))
            with patch.object(cli.os, 'scandir', changed_case):
                self.invoke(2, *self.reopen(approved))
            build.assert_not_called()

    def test_no_report_if_an_earlier_handle_changed_or_delivery_failed(self):
        approved = self.save()
        first, _, last = (row[0] for row in self.rows)
        original = self.files[first]

        def changed(handle, *args):
            if self.disk.opened[handle.value] == last:
                self.files[first] = b'!' + original[1:]
            return self.disk.read(handle, *args)

        with patch.object(self.kernel, 'ReadFile', side_effect=changed), patch.object(httpx, 'MockTransport') as build:
            self.invoke(2, *self.reopen(approved))
            build.assert_not_called()
        self.files[first] = original
        replay = cli.series._replay_all

        def replaced(replies):
            result = replay(replies)
            self.disk.ids[last] += 1
            return result

        with patch.object(cli.series, '_replay_all', replaced):
            self.invoke(2, *self.reopen(approved))
        with patch.object(httpx.MockTransport, 'handle_request', return_value=httpx.Response(200, content=b'PRIVATE')):
            self.invoke(2, *self.reopen(approved))

    def test_failed_publication_discards_only_our_private_stage(self):
        before = self.files.copy()
        for operation in ('WriteFile', 'FlushFileBuffers'):
            with patch.object(self.kernel, operation, side_effect=OSError('PRIVATE')):
                self.invoke(2, *self.create())
            self.assertEqual(self.files, before)
        self.disk.fail_at = 1
        self.invoke(2, *self.create())
        self.assertEqual(self.files, before)
        self.disk.fail_at = None
        self.disk.io_status = -1073741771
        self.invoke(2, *self.create())
        self.assertEqual(self.files, before)
        self.disk.io_status = 0
        self.assertEqual(self.disk.commits, 2)
        self.assertEqual(self.disk.ntdll.NtSetInformationFile.call_count, 2)
        self.assertEqual([call.args[1] for call in self.kernel.SetFileInformationByHandle.call_args_list],
                         [4, 4, 4, 4])

    def test_unprotected_stage_or_wrong_readback_never_publishes(self):
        before = self.files.copy()

        def acl(security, kernel, handle):
            path = self.disk.opened[handle.value]
            if path == self.home:
                return self.api.directory
            return self.api.file + ('(A;;FR;;;WD)' if path.suffix == '.tmp' else '')

        with patch.object(storage, '_descriptor', side_effect=acl):
            self.invoke(2, *self.create())
            self.kernel.WriteFile.assert_not_called()
        self.assertEqual(self.files, before)

        def corrupt(handle, content, length, *args):
            return self.disk.write(handle, b'!' + content[1:], length, *args)

        with patch.object(self.kernel, 'WriteFile', side_effect=corrupt):
            self.invoke(2, *self.create())
        self.assertEqual(self.files, before)
        self.assertEqual(self.disk.commits, 0)
        self.disk.ntdll.NtSetInformationFile.assert_not_called()

    def test_consent_and_no_access_to_other_modes(self):
        save = self.create()
        replay = self.reopen('a' * 64)
        for args in (replay[:-1], replay[:-2], replay + save, save + ['--confirm-replay'],
                     save + ['--confirm-get'], replay + ['--output', 'PRIVATE'], replay + ['--port', '1'],
                     save[:-2] + replay[-2:], ['--review-failures', 'PRIVATE.har']):
            self.invoke(2, *args)
        self.kernel.CreateFileW.assert_not_called()


@unittest.skipUnless(os.name == 'nt', 'requires a fixed local Windows drive with ACL support')
class NativeWindows(_Series, unittest.TestCase):
    def write(self, path, data):
        with ExitStack() as stack:
            storage._Windows(path).input_file(stack, path, len(data), data)

    def test_owner_only_permissions_exclusive_save_and_replay_locks(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve(strict=True)
        self.prepare(base / 'Owner HAR')
        approved = self.invoke(0, *self.create())['manifest_sha256']
        private.assert_windows_private(self, self.file)
        self.invoke(2, *self.create(list(reversed(self.rows))))
        self.assertEqual(hashlib.sha256(self.file.read_bytes()).hexdigest(), approved)
        self.assertEqual(sorted(path.name for path in self.home.iterdir()),
                         sorted([self.file.name, *(row[0].name for row in self.rows)]))
        replay = cli.series._replay_all

        def held(replies):
            for path in [self.home, self.file, *(row[0] for row in self.rows)]:
                with self.assertRaises(OSError):
                    path.rename(path.with_name('moved'))
                if path != self.home:
                    with self.assertRaises(OSError), path.open('r+b'):
                        self.fail('permitted concurrent writes')
            return replay(replies)

        with patch.object(cli.series, '_replay_all', held):
            self.assertEqual(len(self.invoke(0, *self.reopen(approved))['entries']), 3)
        os.link(self.rows[-1][0], self.home / 'alias.har')
        with patch.object(httpx, 'MockTransport') as build:
            self.invoke(2, *self.reopen(approved))
            build.assert_not_called()
