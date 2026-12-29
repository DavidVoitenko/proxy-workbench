"""Everybody gets the published file: nothing of the computer goes into a build, and the comparison names what differs."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import gzip
import hashlib
import io
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'packaging'))
try:
    import build_linux_appimage as appimage
    import notices
    import repeat_build as repeat
finally:
    sys.path.pop(0)

WORKFLOWS = ROOT / '.github' / 'workflows'


def pack(path, files, *, date=(2026, 5, 6, 7, 8, 10), mode=0o600, system=0, level=1):
    with zipfile.ZipFile(path, 'w') as archive:
        for name, data in files.items():
            item = zipfile.ZipInfo(name, date)
            item.create_system, item.external_attr, item.compress_type = system, mode << 16, zipfile.ZIP_DEFLATED
            archive.writestr(item, data, compresslevel=level)
    return path


class Repeat(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()

    def ask(self, *arguments):
        """(exit code, printed text) of the command."""
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = repeat.main([str(item) for item in arguments])
        return code, out.getvalue()

    def test_dates_rights_and_system_do_not_go_into_the_wheel(self):
        files = {'b.py': b'print(1)\n' * 50, 'a.dist-info/RECORD': b'x'}
        one = pack(self.home / 'one.whl', files)
        two = pack(self.home / 'two.whl', files, date=(2025, 1, 2, 3, 4, 6), mode=0o755, system=3, level=9)
        self.assertNotEqual(one.read_bytes(), two.read_bytes())
        self.assertEqual(repeat.level_zip(one).read_bytes(), repeat.level_zip(two).read_bytes())
        with zipfile.ZipFile(one) as archive:
            self.assertEqual({name: archive.read(name) for name in archive.namelist()}, files)
            self.assertEqual(archive.namelist(), list(files))       # The metadata of a wheel stays at the end.
            self.assertEqual({item.date_time for item in archive.infolist()}, {repeat.EPOCH})
        self.assertEqual([path.name for path in self.home.iterdir() if path.is_dir()], [])

    def test_a_wheel_from_windows_becomes_the_one_from_linux(self):
        def wheel(name, metadata):
            digest = base64.urlsafe_b64encode(hashlib.sha256(metadata).digest()).decode().rstrip('=')
            return pack(self.home / name, {'a.py': b'1', 'a.dist-info/METADATA': metadata,
                                           'a.dist-info/RECORD': f'a.py,,\na.dist-info/METADATA,sha256={digest},{len(metadata)}\n'.encode()})

        linux, windows = wheel('linux.whl', b'Name: a\n\nText\n'), wheel('windows.whl', b'Name: a\r\n\r\nText\r\n')
        self.assertEqual(repeat.level_zip(windows).read_bytes(), repeat.level_zip(linux).read_bytes())

    @unittest.skipUnless((ROOT / '.git').exists(), 'needs the Git checkout')
    def test_settings_of_git_do_not_change_the_source(self):
        def archive(**settings):
            env = {'GIT_CONFIG_COUNT': str(len(settings))}
            for number, (name, value) in enumerate(settings.items()):
                env |= {f'GIT_CONFIG_KEY_{number}': name.replace('__', '.'), f'GIT_CONFIG_VALUE_{number}': value}
            with mock.patch.dict(os.environ, env):
                return repeat.git_archive('--format=tar', 'HEAD', '--', 'LICENSE', 'README.md', 'run.sh')

        plain = archive()
        self.assertEqual(archive(tar__umask='0077', core__autocrlf='true', core__eol='crlf'), plain)
        with tarfile.open(fileobj=io.BytesIO(plain)) as saved:
            self.assertNotIn(b'\r\n', saved.extractfile('LICENSE').read())

    @unittest.skipUnless((ROOT / '.git').exists(), 'needs the Git checkout')
    def test_the_copy_for_a_build_comes_from_the_commit(self):
        folder = self.home / 'source'
        repeat.snapshot(folder, ['LICENSE', 'extensions/browser/shared'])
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ['LICENSE', 'extensions'])
        self.assertTrue((folder / 'extensions/browser/shared/popup.js').is_file())

    def test_the_unpacked_source_archive_needs_no_git(self):
        root = self.home / 'unpacked'
        (root / 'part/__pycache__').mkdir(parents=True)
        for name in ('LICENSE', 'part/a.py', 'part/__pycache__/a.pyc'):
            (root / name).write_bytes(name.encode())
        with mock.patch.object(repeat, 'ROOT', root):
            repeat.snapshot(self.home / 'copy', ['LICENSE', 'part'])
        self.assertEqual(sorted(path.relative_to(self.home / 'copy').as_posix() for path in (self.home / 'copy').rglob('*') if path.is_file()),
                         ['LICENSE', 'part/a.py'])

    def test_the_wheel_needs_the_very_setuptools(self):
        with mock.patch.object(repeat.importlib.metadata, 'version', return_value='1.0'):
            code, text = self.ask('build', 'wheel', '--into', self.home / 'mine')
        self.assertEqual(code, 2)
        self.assertIn(f'pip install setuptools=={repeat.SETUPTOOLS}', text)

    def test_two_builds_have_as_little_as_possible_in_common(self):
        seen = []

        def build(command, *, env, check, umask=None):
            files = Path(command[command.index('--into') + 1])
            seen.append((env['TZ'], env['LC_ALL'], env['PYTHONHASHSEED'], env['TMPDIR'], str(files), umask))
            files.mkdir(parents=True)
            pack(files / 'a.whl', {'a.py': b'1'}, date=(2020 + len(seen) * self.clock, 1, 1, 0, 0, 0))

        for self.clock, wanted in ((0, 0), (1, 1)):
            seen.clear()
            with self.subTest(clock=self.clock), mock.patch.object(repeat.subprocess, 'run', side_effect=build):
                self.assertEqual(self.ask('twice', 'wheel', '--into', self.home / str(self.clock))[0], wanted)
            for first, second in zip(*seen, strict=True):
                if first is not None:                       # Windows has no such rights.
                    self.assertNotEqual(first, second)

    def test_compare_tells_bytes_contents_and_differences_apart(self):
        mine = pack(self.home / 'mine.whl', {'a.py': b'1' * 99, 'b.py': b'2'})
        same = self.home / 'same.whl'
        same.write_bytes(mine.read_bytes())
        self.assertEqual(self.ask('compare', mine, same)[0], 0)
        other = pack(self.home / 'other.whl', {'b.py': b'2', 'a.py': b'1' * 99}, level=9)
        code, text = self.ask('compare', mine, other)
        self.assertEqual((code, text.split()[0]), (1, 'CONTENTS'))
        self.assertEqual(self.ask('compare', mine, other, '--contents')[0], 0)
        changed = pack(self.home / 'changed.whl', {'a.py': b'1' * 99, 'b.py': b'3', 'c.py': b'4'})
        for extra in ((), ('--contents',)):
            code, text = self.ask('compare', mine, changed, *extra)
            self.assertEqual((code, text.split()[0]), (1, 'DIFFERENT'))
            self.assertIn('b.py  (different)', text)
            self.assertIn('c.py  (not in the first file)', text)
            self.assertNotIn('a.py', text)

    def test_a_file_that_is_not_opened_is_never_called_the_same(self):
        for name in ('setup.exe', 'image.dmg'):
            for number, folder in enumerate(('a', 'b')):
                (self.home / folder).mkdir(exist_ok=True)
                (self.home / folder / name).write_bytes(bytes([number]))
            code, text = self.ask('compare', self.home / 'a' / name, self.home / 'b' / name, '--contents')
            self.assertEqual((code, text.split()[0]), (1, 'DIFFERENT'))

    def test_two_entries_with_one_name_stop_the_comparison(self):
        path = self.home / 'double.zip'
        with zipfile.ZipFile(path, 'w') as archive, self.assertWarns(UserWarning):
            archive.writestr('a', b'1')
            archive.writestr('a', b'2')
        code, text = self.ask('compare', path, pack(self.home / 'good.zip', {'a': b'2'}))
        self.assertEqual(code, 2)
        self.assertIn('two entries', text)

    def test_the_source_archive_is_compared_without_its_compression_but_with_its_rights(self):
        def make(name, *, level, mode=0o664):
            raw = io.BytesIO()
            with tarfile.open(fileobj=raw, mode='w') as archive:
                item = tarfile.TarInfo('proxy-workbench/run.sh')
                item.size, item.mode = 4000, mode
                archive.addfile(item, io.BytesIO(b'ab' * 2000))
            (self.home / name).write_bytes(gzip.compress(raw.getvalue(), level, mtime=level))
            return self.home / name

        mine, other = make('mine.tar.gz', level=1), make('other.tar.gz', level=9)
        self.assertEqual(self.ask('compare', mine, other, '--contents')[0], 0)
        self.assertEqual(self.ask('compare', mine, make('rights.tar.gz', level=9, mode=0o775), '--contents')[0], 1)

    def image(self, name, *, runtime=b'r' * 36, files=()):
        """An image whose file system `unsquashfs` below turns into `files`."""
        size = 64 + len(runtime) + 64
        head = bytearray(64)
        head[:4], head[8:11] = b'\x7fELF', b'AI\x02'
        struct.pack_into('<Q', head, 40, size - 64)
        struct.pack_into('<HH', head, 58, 64, 1)
        path = self.home / name
        path.write_bytes(bytes(head) + runtime + b's' * 64 + repr(dict(files)).encode())
        return path, size

    def unsquashfs(self, command, **_):
        offset, folder, image = int(command[command.index('-offset') + 1]), Path(command[command.index('-dest') + 1]), Path(command[-1])
        for name, data in eval(image.read_bytes()[offset:]).items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(data)

    def test_an_appimage_is_opened_and_never_started(self):
        first, _ = self.image('first.AppImage', files={'AppRun': b'1', 'usr/bin/mihomo': b'2'})
        second, _ = self.image('second.AppImage', files={'AppRun': b'1', 'usr/bin/mihomo': b'3'}, runtime=b'q' * 36)
        with (mock.patch.object(repeat.shutil, 'which', return_value='/usr/bin/unsquashfs'),
              mock.patch.object(repeat.subprocess, 'run', side_effect=self.unsquashfs) as run):
            code, text = self.ask('compare', first, second)
        self.assertEqual(code, 1)
        self.assertIn('usr/bin/mihomo  (different)', text)
        self.assertIn('(runtime)  (different)', text)
        self.assertNotIn('AppRun', text)
        self.assertEqual({call.args[0][0] for call in run.call_args_list}, {'unsquashfs'})
        with mock.patch.object(repeat.shutil, 'which', return_value=None):
            self.assertIn('squashfs-tools', self.ask('compare', first, second)[1])

    def test_the_modules_inside_the_program_have_names_too(self):
        library = pack(self.home / 'library.zip', {'os.pyc': b'os'}).read_bytes()

        class Modules:
            toc = ['proxy_workbench.cli']

            def extract(self, name, raw=False):
                return f'{name} {raw}'.encode()

        class Archive:
            toc = {'libz.so.1': (0, 0, 0, 1, 'b'), 'base_library.zip': (0, 0, 0, 1, 'x'), 'PYZ.pyz': (0, 0, 0, 0, 'z')}
            extract = staticmethod({'libz.so.1': b'z', 'base_library.zip': library}.__getitem__)

            def __init__(self, _):
                pass

            def open_embedded_archive(self, _):
                return Modules()

        fake = {'PyInstaller': mock.Mock(), 'PyInstaller.archive': mock.Mock(), 'PyInstaller.archive.readers': mock.Mock(CArchiveReader=Archive)}
        with mock.patch.dict(sys.modules, fake):
            self.assertEqual(dict(repeat._program('program')), {'libz.so.1': b'z', 'base_library.zip/os.pyc': b'os',
                                                                'PYZ.pyz/proxy_workbench.cli': b'proxy_workbench.cli True'})

    def test_versions_of_an_appimage_are_a_list_for_pip(self):
        parts = [notices.Part('Python', '3.12.9', 'PSF-2.0', 'https://python.example'), notices.Part('certifi', '2026.1.2', 'MPL-2.0', 'https://certifi.example'),
                 notices.Part('OpenSSL', '3.0.2-0ubuntu1', 'Apache-2.0', 'https://openssl.example'), notices.Part('AppImage runtime', '', 'MIT', ''),
                 notices.Part('Lists of servers and networks (MIT)', '', 'MIT', '')]
        text = notices.render('Title', 'Lead', parts) + '\nMihomo\n\nName | Version | License | Source\ngo-lzo | v1 | GPL | -\n'
        path, _ = self.image('one.AppImage', files={f'usr/share/licenses/proxy-workbench/{notices.licences.NAME}': text.encode()})
        with (mock.patch.object(repeat.shutil, 'which', return_value='/usr/bin/unsquashfs'),
              mock.patch.object(repeat.subprocess, 'run', side_effect=self.unsquashfs)):
            code, printed = self.ask('versions', path)
        self.assertEqual((code, printed.splitlines()), (0, ['certifi==2026.1.2', '# OpenSSL 3.0.2-0ubuntu1 https://openssl.example',
                                                           '# Python 3.12.9 https://python.example']))

    def test_the_image_gets_fixed_dates_and_no_labels_of_the_system(self):
        class Stop(Exception):
            pass

        def frozen(folder, *_, **__):
            folder.mkdir()
            (folder / 'AppRun').write_bytes(b'')
            return {}

        def tool(command, **_):
            if command[0] != 'mksquashfs':
                raise Stop
            Path(command[2]).write_bytes(b'hsqs')

        with (mock.patch.object(appimage, 'runtime_bytes', return_value=(b'', 'x86_64')), mock.patch.object(appimage, 'missing_build_tools', return_value=[]),
              mock.patch.object(appimage, 'tools', return_value={'mksquashfs': 'mksquashfs', 'unsquashfs': 'unsquashfs'}),
              mock.patch.object(appimage, 'frozen_appdir', side_effect=frozen), mock.patch.dict(os.environ, SOURCE_DATE_EPOCH='1'),
              mock.patch.object(appimage.subprocess, 'run', side_effect=tool) as run, self.assertRaises(Stop)):
            appimage.build_image(self.home / 'a.AppImage', None, None)
        pack, unpack = run.call_args_list
        self.assertEqual(unpack.kwargs['umask'], 0o022)     # Else nobody with a strict umask can build it.
        command, env = pack.args[0], pack.kwargs['env']
        for option in ('-mkfs-time', '-all-time'):
            self.assertEqual(command[command.index(option) + 1], '315532800')
        self.assertIn('-no-xattrs', command)
        self.assertNotIn('SOURCE_DATE_EPOCH', env)          # mksquashfs refuses the options together with it.

    @unittest.skipUnless((ROOT / '.git').exists(), 'needs the Git checkout')
    def test_the_program_is_frozen_with_one_order_of_sets(self):
        real = subprocess.run

        def run(command, **options):
            if 'PyInstaller' in command:
                raise InterruptedError(command[:command.index('PyInstaller')], options['env'])
            return real(command, **options)

        with (mock.patch.object(appimage, 'freezer_available', return_value=True), mock.patch.object(appimage, 'check_dependencies'),
              mock.patch.dict(os.environ, PYTHONHASHSEED='7', PYTHONPATH='/elsewhere'),
              mock.patch.object(appimage.subprocess, 'run', side_effect=run), self.assertRaises(InterruptedError) as caught):
            appimage.frozen_appdir(self.home / 'Test.AppDir', self.home, 'x86_64')
        command, env = caught.exception.args
        self.assertFalse({'-I', '-E'} & set(command))        # Python would ignore the number.
        self.assertLessEqual({'-P', '-s'}, set(command))
        self.assertEqual({name: value for name, value in env.items() if name.startswith('PYTHON')},
                         {'PYTHONHASHSEED': '1', 'PYTHONDONTWRITEBYTECODE': '1'})

    def test_the_release_and_the_check_use_the_same_command_and_versions(self):
        release, check = ((WORKFLOWS / name).read_text(encoding='utf-8') for name in ('release.yml', 'repeat-build.yml'))
        for kind in ('source', 'wheel'):
            self.assertIn(f'python packaging/repeat_build.py build {kind} --into dist\n', release)
        for name in ('setuptools', 'pyinstaller'):
            pins = [set(re.findall(name + r'==([\w.]+)', text)) for text in (release, check)]
            self.assertEqual(*pins, name)
            self.assertEqual(len(pins[0]), 1, name)
        self.assertEqual(set(re.findall(r'setuptools==([\w.]+)', check)), {repeat.SETUPTOOLS})
        images = set(re.findall(r'- os: (\S+)\n +arch: (\S+)', release.split('\n  linux-appimage:\n', 1)[1].split('\n  linux-desktop:\n', 1)[0]))
        self.assertEqual(set(re.findall(r'- \{os: (\S+), arch: (\w+)\}', check)), images)
        self.assertNotIn('secrets.', check)
        self.assertNotRegex(check, r'(?m)^ +[a-z-]+: write\b')
        for guide in ('repeat-build.md', 'repeat-build.ru.md'):
            text = (ROOT / 'docs/development' / guide).read_text(encoding='utf-8')
            self.assertIn(f'setuptools=={repeat.SETUPTOOLS}', text)
            self.assertIn('pyinstaller==' + re.search(r'pyinstaller==([\w.]+)', check)[1], text)


if __name__ == '__main__':
    unittest.main()
