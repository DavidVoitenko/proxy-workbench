"""The next version of an AppImage or of a portable kit, opened beside the one that was used. Only temporary folders."""
import contextlib
import errno
import io
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import older_profile, portable_profile

NEW = '4.8.0'


class OlderProfile(unittest.TestCase):
    linux = True

    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir='/tmp' if os.name == 'posix' else None))).resolve()
        self.said = self.enterContext(contextlib.redirect_stderr(io.StringIO()))

    def base(self, version, extra=''):
        return self.folder / (f'proxy-workbench-{version}-linux-x86_64{extra}.AppImage.profile' if self.linux
                              else f'proxy-workbench-{version}-windows-x64-portable{extra}')

    def used(self, version, text='mine', at=None, extra=''):
        """A profile after some weeks."""
        base = self.base(version, extra)
        data = base / 'data'
        for folder in (base, data, data / 'unblock', data / 'home', data / 'cache', data / 'tmp'):
            folder.mkdir(mode=0o700)
        (data / desktop.PORTABLE_PROFILE_ID).write_bytes(portable_profile.PROFILE_CONTENT)
        (data / 'unblock' / 'nodes.json').write_text(text, 'utf-8')
        (data / 'cache' / 'old').write_text('x', 'utf-8')
        (data / 'workbench.lock').touch()
        link = sqlite3.connect(data / 'proxies.sqlite3')
        link.execute('CREATE TABLE marks(text)')
        link.execute('INSERT INTO marks VALUES(?)', (text,))
        link.commit()
        link.close()
        (data / 'gui-address.json').write_text('{}', 'utf-8')
        if at:
            os.utime(data / 'gui-address.json', (at, at))
        return data

    def bring(self, *argv, base=None, version=NEW):
        return older_profile.bring(base or self.base(version), list(argv), linux=self.linux, version=version)

    def read(self, base):
        return (base / 'data' / 'unblock' / 'nodes.json').read_text('utf-8')

    def test_the_data_come_along_and_the_earlier_copy_stays_whole(self):
        old = self.used('4.7.0')
        before = {path.relative_to(old): path.read_bytes() for path in old.rglob('*') if path.is_file() and path.suffix != '.lock'}
        self.assertEqual(self.bring(), '4.7.0')
        new = self.base(NEW) / 'data'
        self.assertEqual(self.read(self.base(NEW)), 'mine')
        link = sqlite3.connect(new / 'proxies.sqlite3')
        self.assertEqual(link.execute('SELECT text FROM marks').fetchone(), ('mine',))
        link.close()
        self.assertFalse((new / 'cache').exists() or (new / 'workbench.lock').exists())
        self.assertIn('4.7.0', self.said.getvalue())
        self.assertEqual(before, {path.relative_to(old): path.read_bytes() for path in old.rglob('*')
                                  if path.is_file() and path.suffix != '.lock'})
        self.assertEqual([path.name for path in self.folder.iterdir() if path.name.startswith('.')], [])
        # A second start finds data of its own, whatever happens in the earlier copy.
        (old / 'unblock' / 'nodes.json').write_text('changed later', 'utf-8')
        self.assertIsNone(self.bring())
        self.assertEqual(self.read(self.base(NEW)), 'mine')

    def test_the_copy_that_was_used_last_counts_and_a_newer_one_never(self):
        self.used('4.6.1', 'older', at=2_000)
        self.used('4.3.0', 'used last', at=3_000)
        self.used('4.9.0', 'from the future', at=4_000)
        self.assertEqual(self.bring(), '4.3.0')
        self.assertEqual(self.read(self.base(NEW)), 'used last')
        self.assertIsNone(self.bring(version='4.3.0', base=self.base('4.3.0', ' (1)')))

    def test_a_question_for_the_version_makes_no_difference(self):
        """Somebody has asked the new file for its version or its folders first. That leaves only our mark and empty folders."""
        self.used('4.7.0')
        for argv in (['--version'], ['--print-paths'], ['run', '--data', 'x'], ['--status'], ['--quit']):
            self.assertIsNone(self.bring(*argv))
        data = self.base(NEW) / 'data'
        (data / 'home').mkdir(parents=True, mode=0o700)
        (data / desktop.PORTABLE_PROFILE_ID).write_bytes(portable_profile.PROFILE_CONTENT)
        (data / 'home' / 'something').write_text('made by the question', 'utf-8')
        self.assertEqual(self.bring('--no-browser'), '4.7.0')
        self.assertEqual(self.read(self.base(NEW)), 'mine')

    def test_a_copy_with_data_of_its_own_or_another_name_is_left_alone(self):
        self.used('4.7.0')
        self.used(NEW, 'my own')
        self.assertIsNone(self.bring())
        self.assertEqual(self.read(self.base(NEW)), 'my own')
        apart = self.folder / ('Work.AppImage.profile' if self.linux else 'Work')
        self.assertIsNone(self.bring(base=apart))
        self.assertFalse(apart.exists())

    def test_an_older_file_with_a_shorter_name_counts_too(self):
        """The guide for Linux calls the file Workbench.AppImage. The next one is opened with the name of its release."""
        if not self.linux:
            return
        self.used('4.6.1', 'older', at=1_000)
        self.used('4.7.0', at=2_000).parent.rename(self.folder / 'Workbench.AppImage.profile')
        self.assertEqual(self.bring(), 'Workbench.AppImage')
        self.assertEqual(self.read(self.base(NEW)), 'mine')
        # The other way round he has chosen the name of the new file himself, and it is a copy apart.
        self.assertIsNone(self.bring(base=self.folder / 'Other.AppImage.profile'))

    def test_what_is_not_ours_is_not_read(self):
        foreign = self.base('4.7.0') / 'data'
        foreign.mkdir(parents=True)
        (foreign / 'unblock').mkdir()
        (foreign / 'unblock' / 'nodes.json').write_text('planted', 'utf-8')
        self.assertIsNone(self.bring())                                     # Without our mark.
        (foreign / desktop.PORTABLE_PROFILE_ID).write_text('something else', 'utf-8')
        self.assertIsNone(self.bring())
        if os.name == 'posix':
            real = self.used('4.6.1')
            self.base('4.5.0').symlink_to(real.parent)
            os.utime(real / 'gui-address.json', (1, 1))
            self.assertEqual(older_profile.find(self.base(NEW), linux=self.linux, version=NEW)[1], '4.6.1')
            (real / 'unblock' / 'link').symlink_to('/etc/hosts')
            with self.assertRaises(ValueError):
                self.bring()
            self.assertFalse(self.base(NEW).exists())

    def test_the_older_copy_ends_first(self):
        data = self.used('4.7.0')
        layout = SimpleNamespace(data=data, portable=True)
        lock = desktop.InstanceLock(layout)
        self.assertTrue(lock.acquire())
        lock.publish(desktop.Instance(1, 'test', 'token', version='4.7.0'))

        def end(control, token, request, **_):
            self.assertEqual(request, dict(action='quit', reason='newer'))

            def later():
                time.sleep(.3)
                (data / 'unblock' / 'nodes.json').write_text('written at the end', 'utf-8')
                lock.release()
            threading.Thread(target=later).start()
            return dict(ok=True, bye=True)
        with patch.object(desktop, 'control_request', side_effect=end):
            self.assertEqual(self.bring(), '4.7.0')
        self.assertEqual(self.read(self.base(NEW)), 'written at the end')

    def test_one_that_goes_on_is_named_and_nothing_is_copied(self):
        lock = desktop.InstanceLock(SimpleNamespace(data=self.used('4.7.0'), portable=True))
        self.assertTrue(lock.acquire())
        self.addCleanup(lock.release)
        with self.assertRaisesRegex(ValueError, '4.7.0'):
            self.bring()
        self.assertFalse(self.base(NEW).exists())

    def test_without_room_or_after_a_cut_the_next_start_tries_again(self):
        self.used('4.7.0')
        with patch.object(older_profile.shutil, 'disk_usage', return_value=SimpleNamespace(free=1000)), \
                self.assertRaisesRegex(ValueError, 'MB|МБ'):
            self.bring()
        with patch.object(older_profile.shutil, 'copytree', side_effect=OSError(28, 'full')), self.assertRaisesRegex(ValueError, '4.7.0'):
            self.bring()
        self.assertEqual([path.name for path in self.folder.iterdir()], [self.base('4.7.0').name])
        half = self.folder / f'.{self.base(NEW).name}.bringing'             # The power went in the middle of the copy.
        half.mkdir()
        (half / 'proxies.sqlite3').write_bytes(b'half')
        self.assertEqual(self.bring(), '4.7.0')
        self.assertFalse(half.exists())
        self.assertEqual(self.read(self.base(NEW)), 'mine')


class OlderKit(OlderProfile):
    linux = False

    def test_each_kit_in_the_folder_of_its_zip(self):
        """As "Extract all" of Windows leaves them."""
        old = self.used('4.7.0').parent
        shelf = self.folder / 'proxy-workbench-4.7.0-windows-x64-portable-kit'
        shelf.mkdir()
        old.rename(shelf / old.name)
        base = self.folder / f'proxy-workbench-{NEW}-windows-x64-portable-kit' / self.base(NEW).name
        base.mkdir(parents=True)
        (base / 'proxy-workbench-gui.exe').write_bytes(b'MZ')
        self.assertEqual(self.bring(base=base), '4.7.0')
        self.assertEqual(self.read(base), 'mine')
        self.assertTrue((base / 'proxy-workbench-gui.exe').is_file())
        self.assertEqual(sorted(path.name for path in base.parent.iterdir()), [base.name])


@unittest.skipUnless(os.name == 'posix', 'the folders of an AppImage')
class FirstStart(unittest.TestCase):
    def test_the_start_of_the_appimage_asks_for_it(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir='/tmp'))).resolve()
        base = folder / 'proxy-workbench-99.0.0-linux-x86_64.AppImage.profile'
        with patch.object(older_profile, 'bring') as bring, patch.object(desktop, 'activate_portable'), \
                patch.dict(os.environ), patch.dict(portable_profile.login), patch.object(tempfile, 'tempdir', None):
            portable_profile.prepare(base, ['--no-browser'], linux=True)
        bring.assert_called_once_with(base, ['--no-browser'], linux=True)
        self.assertTrue((base / 'data' / desktop.PORTABLE_PROFILE_ID).is_file())


class FullDisk(unittest.TestCase):
    """It said "move the AppImage to a private writable location on ext4" to somebody who only had to free some space."""

    def said(self, problem, **options):
        words = io.StringIO()
        with contextlib.redirect_stderr(words), patch.object(portable_profile.sys, 'argv', ['program', '--version']):
            self.assertEqual(portable_profile.failure(problem, Path('/somewhere'), **options), 2)
        return words.getvalue()

    def test_a_full_disk_is_called_a_full_disk(self):
        full = sqlite3.OperationalError('database or disk is full')
        full.sqlite_errorcode = sqlite3.SQLITE_FULL
        for problem in (OSError(errno.ENOSPC, 'No space left'), full):
            for linux in (True, False):
                text = self.said(problem, linux=linux)
                self.assertRegex(text, 'the disk is full|закончилось место')
                self.assertNotRegex(text, 'ext4|NTFS|sudo')
        self.assertRegex(self.said(PermissionError(errno.EACCES, 'denied'), linux=True), 'ext4')
        self.assertIn('own words', self.said(ValueError('own words'), linux=True))


if __name__ == '__main__':
    unittest.main()
