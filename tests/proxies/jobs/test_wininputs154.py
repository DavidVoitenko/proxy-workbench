"""Loopback staged checks on Windows, with a Win32 call model on other hosts."""
import hashlib
import json
import os
from pathlib import PureWindowsPath
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.proxies.sources import importer
from proxy_workbench.proxies.jobs import store as jobs, run_inputs
from proxy_workbench.base.storage import private_windows as win
from tests.web.api import test_files247 as staged
from tests.vpn.sharing import test_privatewin322 as private
from tests.proxies.checks.test_api_combined_run import A, B


class InputModel:
    """Reuse the database tests' volume, ACL and handle model. Only one file is open at a time."""
    home = PureWindowsPath('C:/workspace')

    def __init__(self, case):
        self.api = private.WindowsApiTests()
        case.addCleanup(self.api.doCleanups)
        self.api.setUp()
        case.enterContext(patch.object(run_inputs, 'os', SimpleNamespace(name='nt')))
        self.folder = False
        self.files = {}
        self.volume = 0
        self.kernel = self.api.kernel
        self.kernel.CreateFileW.side_effect = self.open
        self.kernel.GetFileType.return_value = 1
        self.kernel.GetFileInformationByHandle.side_effect = self.info
        self.kernel.WriteFile.side_effect = self.write
        self.kernel.ReadFile.side_effect = self.read

    def open(self, raw, access, share, attributes, disposition, flags, template):
        path = PureWindowsPath(raw)
        if path == self.home:
            return 1
        if path == self.home / 'run-inputs':
            if not self.folder:
                self.folder = True
                return self.api.invalid  # ERROR_FILE_NOT_FOUND
            return 2
        if path.parent != self.home / 'run-inputs':
            raise AssertionError('unapproved directory')
        self.name = path.name
        if disposition == 1:  # CREATE_NEW
            if self.name in self.files:
                return self.api.invalid
            self.files[self.name] = b''
        return 3 if self.name in self.files else self.api.invalid

    def info(self, handle, pointer):
        self.api.info(handle, pointer)
        if handle.value == 3:
            pointer._obj.volume = self.volume
            pointer._obj.size_low = len(self.files[self.name])
        return True

    def write(self, handle, content, length, count, overlapped):
        self.files[self.name] = content
        count._obj.value = length
        return True

    def read(self, handle, buffer, length, count, overlapped):
        content = self.files[self.name][:length]
        buffer[:len(content)] = content
        count._obj.value = len(content)
        return True


class WindowsCalls(unittest.TestCase):
    identifier = 'job-0123456789abcdef'
    content = (A + '\n').encode()

    def setUp(self):
        self.model = InputModel(self)
        self.api = self.model.api
        self.kernel = self.model.kernel

    def write(self):
        run_inputs._write(self.model.home, self.identifier, self.content)

    def read(self):
        item = self.identifier, len(self.content), hashlib.sha256(self.content).hexdigest(), True
        with run_inputs.open_input(self.model.home, item) as stream:
            return stream.read().encode()

    def test_owner_only_at_creation_and_no_sharing_with_writers_or_renames(self):
        self.write()
        self.assertEqual(self.api.created, [self.api.directory, self.api.file])
        self.assertEqual(self.kernel.CreateDirectoryW.call_args.args[1]._obj.descriptor, 1)
        self.assertEqual(self.read(), self.content)
        calls = self.kernel.CreateFileW.call_args_list
        self.assertEqual(len(calls), 7)
        for i, call in enumerate(calls):
            _, access, share, attrs, disposition, flags, _ = call.args
            self.assertTrue(flags & 0x00200000)
            self.assertFalse(share & 6)
            if i == 3:
                self.assertEqual((share, attrs._obj.descriptor, disposition), (0, 2, 1))
            else:
                self.assertEqual((attrs, disposition), (None, 3))
        self.kernel.FlushFileBuffers.assert_called_once()
        self.assertEqual([x.args[0].value for x in self.kernel.CloseHandle.call_args_list], [3, 2, 1] * 2)
        with self.assertRaises(OSError):
            self.write()
        self.kernel.SetFileInformationByHandle.assert_not_called()
        self.kernel.WriteFile.assert_called_once()

    def test_reject_unsafe_paths_disks_and_lengths_before_open(self):
        for root in ('//server/share/data', 'C:relative', 'C:/data:stream', 'C:/bad./workspace'):
            with self.assertRaises(OSError):
                run_inputs._write(PureWindowsPath(root), self.identifier, self.content)
        for name in ('../input', 'C:/private', self.identifier + ':data'):
            with self.assertRaises(jobs.Validation):
                run_inputs._write(self.model.home, name, self.content)
        for size in (-1, True, importer.MAX_IMPORT_BYTES + 1):
            with self.assertRaises(jobs.Validation):
                with run_inputs.open_input(self.model.home, (self.identifier, size, '0' * 64, False)):
                    self.fail()
        self.api.volume_flags = 0
        self.assertRaises(OSError, self.write)
        self.kernel.GetDriveTypeW.return_value = 4
        self.assertRaises(OSError, self.write)
        self.kernel.CreateFileW.assert_not_called()

    def test_links_reparse_device_or_unprotected_acl_stop_before_read(self):
        self.write()
        for self.api.reparse in (1, 2, 3):
            self.assertRaises(jobs.Validation, self.read)
        self.api.reparse = None
        self.api.links = 2
        self.assertRaises(jobs.Validation, self.read)
        self.api.links = 1
        self.model.volume = 1
        self.assertRaises(jobs.Validation, self.read)
        self.model.volume = 0
        self.kernel.GetFileType.return_value = 3
        self.assertRaises(jobs.Validation, self.read)
        self.kernel.GetFileType.return_value = 1
        for field in ('directory', 'file'):
            original = getattr(self.api, field)
            for acl in (original + '(A;;FR;;;WD)', original.replace('D:P', 'D:'),
                        original.replace('O:' + self.api.sid, 'O:SY')):
                with patch.object(self.api, field, acl):
                    self.assertRaises(jobs.Validation, self.read)
        self.kernel.ReadFile.assert_not_called()

    def test_failed_acl_short_write_or_flush_discards_only_our_new_handle(self):
        for i, condition in enumerate(('acl', 'short', 'flush')):
            self.identifier = f'job-{i:016x}'
            with self.subTest(condition=condition):
                self.kernel.WriteFile.reset_mock()
                self.kernel.SetFileInformationByHandle.reset_mock()
                self.kernel.WriteFile.side_effect = None if condition == 'short' else self.model.write
                self.kernel.FlushFileBuffers.return_value = condition != 'flush'
                with patch.object(self.api, 'file', 'D:NO_ACCESS_CONTROL' if condition == 'acl' else self.api.file):
                    self.assertRaises(OSError, self.write)
                if condition == 'acl':
                    self.kernel.WriteFile.assert_not_called()
                self.kernel.SetFileInformationByHandle.assert_called_once()
                handle, action, _, _ = self.kernel.SetFileInformationByHandle.call_args.args
                self.assertEqual((handle.value, action), (3, 4))

    def test_verify_again_after_read_and_parse_only_approved_snapshot(self):
        self.write()
        item = self.identifier, len(self.content), hashlib.sha256(self.content).hexdigest(), True
        with run_inputs.open_input(self.model.home, item) as stream:
            self.model.files[self.model.name] = (B + '\n').encode()
            self.assertEqual(stream.read().encode(), self.content)
        self.assertRaisesRegex(jobs.Validation, 'changed', self.read)
        self.model.files[self.model.name] = self.content
        self.api.acl.side_effect = [self.api.directory, self.api.file, self.api.file, 'D:NO_ACCESS_CONTROL']
        self.assertRaisesRegex(jobs.Validation, 'unavailable', self.read)


class WindowsWorkflow(unittest.TestCase):
    def setUp(self):
        if os.name != 'nt':
            self.model = InputModel(self)
            self.enterContext(patch.object(win, 'PureWindowsPath', return_value=self.model.home))

    # Real loopback server and durable worker, fixture targets only.
    test_http_preview_commit_run_and_result = staged.LoopbackImport.test_from_http_upload_to_the_saved_verdict

    def upload(self):
        case = staged.LocalFiles()
        self.addCleanup(case.doCleanups)
        case.setUp()
        return case

    def test_large_chunk_starts_early(self):
        self.upload().test_large_chunk_starts_before_eof_and_stops_at_the_goal()

    def test_completed_chunks_are_rechecked_before_resume(self):
        self.upload().test_interrupted_handoff_keeps_budget_and_completed_fingerprints()

    def test_acl_error_rolls_back_commit_without_disclosing_a_path(self):
        upload = self.upload()
        review = upload.post(upload.imports + '/preview', 200, **upload.body)
        self.assertFalse((upload.case.home / 'run-inputs').exists())
        with patch.object(win, '_descriptor', side_effect=OSError('private-workspace-name')):
            error = upload.post(upload.imports, 503, **upload.body, preview_digest=review['preview_digest'])
        self.assertIn('E_STATE_SNAPSHOT_STATIC', json.dumps(error))
        for marker in ('private-workspace-name', 'local_input_id', '192.0.2.'):
            self.assertNotIn(marker, json.dumps(error))
        self.assertFalse(upload.case.store.jobs())

    def test_modified_input_after_restart_fails_before_first_check(self):
        upload = self.upload()
        name = upload.stage(A)
        case = upload.case
        case.submit(**upload.run_body(name), check_as_collected=True)
        case.restart_api()
        changed = (B + '\n').encode()
        if os.name == 'nt':
            (case.home / 'run-inputs' / (name + '.txt')).write_bytes(changed)
        else:
            self.model.files[name + '.txt'] = changed
        case.execute('failed')
        self.assertFalse(case.checks)

    @unittest.skipUnless(os.name == 'nt', 'requires Windows kernel and local ACLs')
    def test_native_private_acl_hardlink_and_public_replacement(self):
        upload = self.upload()
        name = upload.stage(A)
        case = upload.case
        path = case.home / 'run-inputs' / (name + '.txt')
        private.assert_windows_private(self, path)
        with self.assertRaises(OSError):
            run_inputs._write(case.home, name, (B + '\n').encode())
        self.assertEqual(path.read_bytes(), (A + '\n').encode())
        other = case.home / 'second-name.txt'
        os.link(path, other)
        case.submit('links', **upload.run_body(name))
        case.execute('failed')
        other.unlink()
        for entry in (path, path.parent):
            with private.public_replacement(entry, directory=entry == path.parent):
                case.submit(entry.name, **upload.run_body(name))
                case.execute('failed')
        self.assertFalse(case.checks)
        case.submit('restored', **upload.run_body(name))
        case.execute('succeeded')
        self.assertEqual(case.checks, [A])
