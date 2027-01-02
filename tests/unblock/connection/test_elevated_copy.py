"""How the lasting helper is copied out of a folder that belongs to the person, while other programs may change that folder."""
from __future__ import annotations

import os
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.unblock.connection import elevated_helper as helper
from proxy_workbench.unblock.nodes.model import UnblockError


@unittest.skipUnless(os.name == 'posix', 'folders are opened by descriptors on macOS and Linux')
class CopyTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(os.path.realpath(self.enterContext(tempfile.TemporaryDirectory())))
        self.source, self.target = self.folder / 'source', self.folder / 'copy'
        (self.source / 'a/b').mkdir(parents=True)
        (self.source / 'a/1').write_text('one')
        (self.source / 'a/b/2').write_text('two')
        (self.source / 'z').write_text('last')
        (self.folder / 'outside/b').mkdir(parents=True)
        (self.folder / 'outside/b/2').write_text('only for the administrator')
        (self.folder / 'secret').write_text('only for the administrator')

    def refused(self, *skip):
        with self.assertRaises(UnblockError) as caught:
            helper._copy(self.source, self.target, skip, os.getuid())
        self.assertEqual(caught.exception.code, 'helper_copy_failed')
        return caught.exception.detail

    def after(self, number, change):
        """Change something as soon as so many files are written."""
        left, real = [number], os.fsync

        def sync(descriptor):
            real(descriptor)
            left[0] -= 1
            if not left[0]:
                change()
        self.enterContext(mock.patch.object(helper.os, 'fsync', sync))

    def copied(self):
        return ''.join(path.read_text() for path in self.target.rglob('*') if path.is_file())

    def test_a_second_name_of_a_file_is_refused(self):
        """It could be one that only the administrator can read, and the copy is open to everybody."""
        os.link(self.folder / 'secret', self.source / 'a/0')
        self.refused()
        self.assertNotIn('only for', self.copied() if self.target.exists() else '')

    def test_a_file_of_a_third_account_is_refused(self):
        info = os.stat(self.source / 'z')
        fields = {name: getattr(info, name) for name in dir(info) if name.startswith('st_')}
        helper._plain(SimpleNamespace(**fields), {info.st_uid})
        for changes in (dict(st_uid=info.st_uid + 1), dict(st_nlink=2), dict(st_mode=stat.S_IFIFO | 0o644), dict(st_mode=stat.S_IFREG | 0o640),
                        dict(st_mode=stat.S_IFDIR | 0o704)):
            with self.assertRaises(UnblockError, msg=changes):
                helper._plain(SimpleNamespace(**{**fields, **changes}), {info.st_uid})
        helper._plain(SimpleNamespace(**{**fields, 'st_mode': stat.S_IFREG | 0o600}), {info.st_uid}, info.st_uid)    # His own one.
        helper._plain(SimpleNamespace(**{**fields, 'st_mode': stat.S_IFDIR | 0o704}), {info.st_uid}, info.st_uid)    # His own folder.
        helper._plain(SimpleNamespace(**{**fields, 'st_mode': stat.S_IFDIR | 0o755}), {info.st_uid})

    def test_a_folder_that_becomes_a_link_meanwhile_leads_nowhere(self):
        def change():
            (self.source / 'a').rename(self.folder / 'away')
            (self.source / 'a').symlink_to(self.folder / 'outside')
        self.after(1, change)
        self.refused()
        self.assertNotIn('only for', self.copied())

    def test_the_way_to_the_program_follows_no_link_either(self):
        """The name was clear, and then a folder above the program was exchanged for a link to a closed place."""
        (self.folder / 'outside/source').mkdir()
        (self.folder / 'outside/source/key').write_text('only for the administrator')
        (self.folder / 'way').symlink_to('outside')
        with mock.patch.object(helper.os.path, 'realpath', str), self.assertRaises(UnblockError):
            helper._copy(self.folder / 'way/source', self.target, (), os.getuid())
        with mock.patch.object(helper.os.path, 'realpath', str), self.assertRaises(UnblockError):
            helper._copy_file(self.folder / 'way/source/key', self.target, 0o644, os.getuid())
        self.assertFalse(self.target.exists())
        (self.folder / 'outside').chmod(0o700)          # Without a link, but nobody else may pass through this folder.
        for asker, good in ((None, False), (os.getuid(), True)):
            with self.subTest(asker=asker):
                if good:
                    helper._copy(self.folder / 'outside/source', self.target, (), asker)
                else:
                    with self.assertRaises(UnblockError):
                        helper._copy(self.folder / 'outside/source', self.target, (), asker)

    def test_an_installation_with_shared_files_is_not_offered_the_helper(self):
        """uv gives each file a second name in a folder of its own."""
        self.assertTrue(helper._whole(self.source))
        os.link(self.source / 'z', self.folder / 'shared')
        self.assertFalse(helper._whole(self.source))
        self.assertTrue(helper._whole(self.source, ('z',)))
        with mock.patch.object(helper.Linux, '_tool', lambda *_: '/bin/x'), mock.patch.object(helper, '_system_python', lambda: '/usr/bin/python3'), \
                mock.patch.object(helper.Path, 'is_dir', lambda path: True), mock.patch.object(helper.Path, 'is_symlink', lambda path: False):
            for fits, expected in ((True, None), (False, 'helper_needs_app')):
                with mock.patch.object(helper, '_whole', lambda *_: fits):
                    self.assertEqual(helper.Linux().problem(), expected)

    def test_a_file_that_changes_after_it_was_read_is_noticed(self):
        for change in (lambda: (self.source / 'a/1').write_text('other'), lambda: (self.source / 'a/new').touch(),
                       lambda: (self.source / 'a/b/2').unlink()):
            with self.subTest(change):
                self.after(3, change)
                self.refused()
                self.target = self.folder / f'copy-{id(change)}'
                (self.source / 'a/b/2').write_text('two')

    def test_the_copy_is_read_once_more(self):
        self.after(3, lambda: (self.target / 'a/1').write_text('0ne'))
        self.refused()

    def test_what_a_running_python_writes_is_no_change(self):
        self.after(1, lambda: (self.source / 'a/__pycache__').mkdir())
        helper._copy(self.source, self.target, (), os.getuid())
        self.assertEqual(sorted(str(path.relative_to(self.target)) for path in self.target.rglob('*')), ['a', 'a/1', 'a/b', 'a/b/2', 'z'])


if __name__ == '__main__':
    unittest.main()
