"""Packages for Debian, Fedora and Arch from the finished program, and that program inside of a package."""
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'packaging'), str(ROOT / 'packaging/linux_packages')]
try:
    import build as packages
    import build_linux_appimage
    import build_linux_portable as portable_builder
    import linux_portable as launcher
finally:
    del sys.path[:2]

SCRIPT = ROOT / 'packaging/linux_packages/proxy-workbench.install'


def app(folder, machine=62):
    """The unpacked AppImage of a release, with small files in the place of the large ones."""
    program = folder / 'usr/bin/proxy-workbench'
    program.parent.mkdir(parents=True)
    program.write_bytes(b'\x7fELF\x02\x01\x01' + bytes(11) + machine.to_bytes(2, 'little') + b'program')
    program.chmod(0o755)
    (program.parent / 'mihomo-linux-amd64-v1.gz').write_bytes(b'core')
    (folder / 'LICENSE').write_bytes(b'licence')
    (folder / 'proxy-workbench.desktop').write_bytes(build_linux_appimage.DESKTOP)
    notices = folder / 'usr/share/licenses/proxy-workbench'
    notices.mkdir(parents=True)
    (notices / 'LICENSES.txt').write_bytes(b'notices')
    shutil.copyfile(ROOT / 'proxy_workbench/tray/app-icon.png', folder / 'proxy-workbench.png')
    return folder


def members(data):
    """An `ar` archive, read by the rules of its format."""
    assert data.startswith(b'!<arch>\n')
    found, place = {}, 8
    while place < len(data):
        head = data[place:place + 60]
        assert head[58:] == b'`\n'
        size = int(head[48:58])
        found[head[:16].decode().strip()] = data[place + 60:place + 60 + size]
        place += 60 + size + size % 2
    return found


def unpacked(data):
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
        return {item.name: (item, archive.extractfile(item).read() if item.isreg() else None) for item in archive}


class Folder(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()


class Deb(Folder):
    def made(self, out='out', arch='x86_64', machine=62):
        folder = self.base / f'app-{arch}'
        appdir = folder if folder.exists() else app(folder, machine)
        with patch('sys.stdout', io.StringIO()) as said:
            packages.main(['--appdir', str(appdir), '--arch', arch, '--format', 'deb', '--version', '4.8.0', '--out', str(self.base / out)])
        name, digest = json.loads(said.getvalue()).popitem()
        data = (self.base / out / name).read_bytes()
        self.assertEqual((self.base / out / f'{name}.sha256').read_text(encoding='ascii'), f'{digest}  {name}\n')
        self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
        return name, data

    def test_the_same_program_gives_the_same_file(self):
        first = self.made()
        time.sleep(1.1)
        for path in (self.base / 'app-x86_64').rglob('*'):
            os.utime(path)
        self.assertEqual(self.made('again'), first)
        self.assertEqual(first[0], 'proxy-workbench_4.8.0_amd64.deb')
        self.assertEqual(self.made(arch='arm64', machine=183)[0], 'proxy-workbench_4.8.0_arm64.deb')

    def test_a_program_for_another_processor_is_refused(self):
        with self.assertRaisesRegex(ValueError, 'not one for arm64'):
            self.made(arch='arm64', machine=62)

    def test_what_is_inside(self):
        parts = members(self.made()[1])
        self.assertEqual(list(parts), ['debian-binary', 'control.tar.gz', 'data.tar.gz'])
        control, data = unpacked(parts['control.tar.gz']), unpacked(parts['data.tar.gz'])
        fields = dict(line.split(': ', 1) for line in control['./control'][1].decode().splitlines() if line[0] != ' ')
        self.assertEqual([fields[name] for name in ('Package', 'Version', 'Architecture', 'Depends')],
                         ['proxy-workbench', '4.8.0', 'amd64', 'libc6 (>= 2.35)'])
        sums = dict(reversed(line.split('  ')) for line in control['./md5sums'][1].decode().splitlines())
        self.assertEqual(sums, {name[2:]: hashlib.md5(body).hexdigest() for name, (_, body) in data.items() if body is not None})
        self.assertTrue(all((item.uid, item.gid, item.mtime) == (0, 0, 315532800) for item, _ in (*control.values(), *data.values())))
        link = data['./usr/bin/proxy-workbench'][0]
        self.assertEqual((link.issym(), link.linkname), (True, '/opt/proxy-workbench/usr/bin/proxy-workbench'))
        self.assertEqual(data['./opt/proxy-workbench/usr/bin/proxy-workbench'][0].mode, 0o755)
        self.assertIn('./opt/proxy-workbench/usr/bin/mihomo-linux-amd64-v1.gz', data)
        self.assertIn('./opt/proxy-workbench/' + launcher.INSTALLED, data)
        self.assertIn(b'\nExec=/usr/bin/proxy-workbench\n', data['./usr/share/applications/proxy-workbench.desktop'][1])
        icon = data['./usr/share/icons/hicolor/256x256/apps/proxy-workbench.png'][1]
        self.assertEqual(struct.unpack('>II', icon[16:24]), (256, 256))
        for name in ('./postinst', './prerm', './postrm'):
            self.assertEqual(control[name][0].mode, 0o755)
            self.assertEqual(subprocess.run(['sh', '-n'], input=control[name][1]).returncode, 0)


@unittest.skipUnless(os.name == 'posix', 'a POSIX shell')
class Leave(Folder):
    def leave(self, shell, people, running=()):
        """The real functions of the packages with folders of this test in the place of /etc, /proc, /opt and /usr."""
        proc = self.base / 'proc'
        for number, program in enumerate(running, 1):
            (proc / str(number)).mkdir(parents=True)
            (proc / str(number) / 'exe').symlink_to(program)
        (self.base / 'passwd').write_text(''.join(f'{name}:x:{uid}:{uid}::{home}:/bin/sh\n' for name, uid, home in people))
        tools, log = self.base / 'tools', self.base / 'log'
        tools.mkdir()
        log.touch()
        for name, body in {'runuser': f'echo "$@" >> {log}', 'timeout': 'shift; exec "$@"', 'stat': 'echo 1001',
                           'proxy-workbench': ':', 'systemctl': f'echo "$@" >> {self.base}/units'}.items():
            (tools / name).write_text(f'#!/bin/sh\n{body}\n')
            (tools / name).chmod(0o755)
        text = packages.functions().replace('/etc/passwd', str(self.base / 'passwd')).replace('/proc/', f'{proc}/')
        text = text.replace('[ -x /usr/bin/proxy-workbench ]', f'[ -x {tools}/proxy-workbench ]')
        text = text.replace('/etc/systemd', f'{self.base}/systemd').replace('/opt/proxy-workbench-helper', f'{self.base}/helper')
        text = text.replace('/run/proxy-workbench-helper.sock', f'{self.base}/helper.sock')
        done = subprocess.run([shell, '-euc', text + '_pwb_leave\necho done'], capture_output=True, text=True, timeout=30,
                              env={'PATH': f'{tools}:/usr/bin:/bin'})
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, 'done\n', ''))
        return [line.partition('/usr/bin/proxy-workbench ')[::2] for line in log.read_text().splitlines()]

    def home(self, name, *files):
        home = self.base / 'home' / name
        home.mkdir(parents=True)
        for file in files:
            (home / file).parent.mkdir(parents=True, exist_ok=True)
            (home / file).touch()
        return home

    def test_only_people_who_use_it_and_each_as_himself(self):
        record, entry = '.proxy-workbench/system-proxy/system-proxy-recovery.json', '.config/autostart/proxy-workbench.desktop'
        people = [('root', 0, self.home('root', record)), ('runs', 1001, self.home('runs')), ('proxy', 1002, self.home('proxy', record)),
                  ('login', 1003, self.home('login', entry)), ('other', 1004, self.home('other')), ('gone', 1005, self.base / 'gone')]
        said = self.leave('sh', people, ['/opt/proxy-workbench/usr/bin/proxy-workbench (deleted)', '/bin/sh'])
        self.assertEqual([(line.split()[1], command) for line, command in said],
                         [('runs', '--quit --uninstall'), ('proxy', '--restore-system-proxy'), ('login', '--autostart off')])
        self.assertIn(f'env -i PATH=/usr/bin:/bin HOME={people[2][2]} USER=proxy XDG_RUNTIME_DIR=/run/user/1002 '
                      'DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1002/bus', said[1][0])

    def test_the_rights_of_the_administrator_go_with_the_program(self):
        units = self.base / 'systemd/system'
        units.mkdir(parents=True)
        (self.base / 'helper/bin').mkdir(parents=True)
        (self.base / '.helper-new-1').mkdir(parents=True)
        (self.base / 'helper.sock').touch()
        for name in ('proxy-workbench-helper.socket', 'proxy-workbench-helper@.service', 'other.service'):
            (units / name).touch()
        self.leave('sh', [])
        self.assertEqual(([path.name for path in units.iterdir()], (self.base / 'helper').exists(),
                          (self.base / '.helper-new-1').exists(), (self.base / 'helper.sock').exists()),
                         (['other.service'], False, False, False))
        self.assertEqual((self.base / 'units').read_text().splitlines(),
                         ['--no-ask-password disable --now proxy-workbench-helper.socket',
                          '--no-ask-password stop proxy-workbench-helper@*.service',
                          '--no-ask-password daemon-reload',
                          '--no-ask-password reset-failed proxy-workbench-helper.socket proxy-workbench-helper@*.service'])

    def test_lone_service_unit_and_staging_leftover_are_removed(self):
        units = self.base / 'systemd/system'
        units.mkdir(parents=True)
        (units / 'proxy-workbench-helper@.service').touch()
        (self.base / '.helper-new-stale').mkdir()
        (self.base / 'helper.sock').touch()
        self.leave('sh', [])
        self.assertEqual(list(units.iterdir()), [])
        self.assertFalse((self.base / '.helper-new-stale').exists())
        self.assertFalse((self.base / 'helper.sock').exists())

    @unittest.skipUnless(shutil.which('dash'), 'dash is the shell of Debian')
    def test_the_shell_of_debian(self):
        self.assertEqual(self.leave('dash', [('other', 1004, self.home('other'))]), [])


class Recipes(unittest.TestCase):
    def test_rpm(self):
        names = sorted(packages.content(app(Path(self.enterContext(tempfile.TemporaryDirectory())) / 'app'), 'rpm'))
        text = packages.spec('4.8.0', 'arm64', Path('/payload'), names)
        self.assertIn('if [ "$1" = 0 ]; then _pwb_leave; fi', text)
        self.assertNotIn(' %u ', text)          # A word with a percent sign is a macro there.
        listed = text.partition('%defattr')[2].splitlines()[1:]
        self.assertEqual({line for line in listed if line != '/opt/proxy-workbench'},
                         {'/' + name for name in names if not name.startswith('opt/')})

    @unittest.skipUnless(os.name == 'posix' and shutil.which('bash'), 'bash is the shell of pacman')
    def test_arch(self):
        """`prepare` takes the one line of the release for this very file. A similar name does not count."""
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        name = 'proxy-workbench_4.8.0_amd64.deb'
        (folder / name).write_bytes(b'package')
        recipe = ROOT / 'packaging/linux_packages/PKGBUILD'
        tools = folder / 'tools'
        tools.mkdir()
        (tools / 'sha256sum').write_text('#!/bin/sh\ncat\n')
        (tools / 'sha256sum').chmod(0o755)
        right, other = f'{"1" * 64}  {name}', f'{"2" * 64}  {name}.sha256'
        (folder / 'SHA256SUMS-4.8.0').write_text(f'{other}\n{right}\n')
        done = subprocess.run(['bash', '-euo', 'pipefail', '-c', f'. {recipe}; pkgver=4.8.0; CARCH=x86_64; prepare'], cwd=folder,
                              env={'PATH': f'{tools}:/usr/bin:/bin'}, capture_output=True, text=True, timeout=30)
        self.assertEqual((done.stdout, done.stderr), (right + '\n', ''))
        text = recipe.read_text(encoding='utf-8')
        self.assertIn('install=proxy-workbench.install', text)
        # The first release with a .deb is 4.8.0. From then on the recipe names the version of the program.
        if tuple(map(int, packages.PRODUCT_VERSION.split('.'))) >= (4, 8, 0):
            self.assertIn(f'\npkgver={packages.PRODUCT_VERSION}\n', text)
        self.assertEqual(subprocess.run(['bash', '-c', f'. {SCRIPT}; type pre_remove post_remove post_upgrade post_install >/dev/null']).returncode, 0)


@unittest.skipUnless(os.name == 'posix' and os.geteuid(), 'an ordinary POSIX account')
class Installed(Folder):
    """The program of an AppImage starts from a folder that a package owns."""

    def setUp(self):
        super().setUp()
        self.folder = self.base / 'opt/proxy-workbench'
        self.program = self.folder / 'usr/bin/proxy-workbench'
        self.program.parent.mkdir(parents=True)
        self.program.touch()
        marker = self.folder / launcher.INSTALLED
        marker.parent.mkdir(parents=True)
        marker.touch()
        self.enterContext(patch.object(sys, 'frozen', True, create=True))
        self.enterContext(patch.object(sys, '_MEIPASS', str(self.folder), create=True))
        self.enterContext(patch.object(sys, 'executable', str(self.program)))
        self.umask = os.umask(0o022)
        self.addCleanup(lambda: os.umask(self.umask))

    def start(self, argv, **environ):
        """What the program itself is called with, and the folders that it knows then."""
        with patch.dict(os.environ, {'HOME': str(self.base), **environ}, clear=True), \
                patch('proxy_workbench.__main__._launches_app', return_value=False), \
                patch('proxy_workbench.__main__.main', return_value=0) as program:
            self.assertEqual(launcher.frozen_main(argv), 0)
            return program.call_args.args[0], os.environ.get('APPDIR'), os.environ.get('APPIMAGE'), os.environ['HOME']

    def test_it_starts_without_a_word_from_outside(self):
        """A login item, a worker and the recovery start the file in /opt by its own path."""
        self.assertEqual(self.start(['--background']), (['--background'], str(self.folder), None, str(self.base)))
        self.assertFalse((self.folder.parent / 'proxy-workbench.profile').exists())

    def test_a_terminal_that_is_an_appimage_changes_nothing(self):
        other = self.base / 'Terminal.AppImage'
        other.touch()
        self.assertEqual(self.start(['--version'], APPIMAGE=str(other), APPDIR='/tmp/.mount_Terminal'),
                         (['--version'], str(self.folder), None, str(self.base)))
        self.assertFalse((self.base / 'Terminal.AppImage.profile').exists())

    def test_start_at_login_is_possible_and_names_this_file(self):
        from proxy_workbench.desktop import autostart, host
        with patch.dict(os.environ, {'HOME': str(self.base)}, clear=True), patch.object(host, 'sys', sys), \
                patch.object(host, '_portable_session', None):
            layout = host.resolve_layout(frozen_=True, platform='linux', home=self.base, executable=self.program)
            self.assertFalse(layout.portable)
            self.assertEqual(autostart.autostart_command(platform='linux', layout=layout)[:2], (str(self.program), '--background'))

    def test_it_offers_the_next_package_of_its_own_kind(self):
        """Nobody but the package manager may write there, so the checked file waits for the person."""
        from proxy_workbench.desktop import host
        from proxy_workbench.desktop.updates import self_install
        marker = self.folder / launcher.INSTALLED
        self.assertEqual(launcher.INSTALLED, self_install.PACKAGE)
        linux = SimpleNamespace(platform='linux', executable=str(self.program), prefix='/usr')
        with patch.object(self_install, 'sys', linux), patch.object(host, 'frozen', return_value=True):
            for kind, machine, name in (('deb', 'x86_64', 'proxy-workbench_9.9.9_amd64.deb'), ('deb', 'aarch64', 'proxy-workbench_9.9.9_arm64.deb'),
                                        ('rpm', 'x86_64', 'proxy-workbench-9.9.9-1.x86_64.rpm'), ('rpm', 'aarch64', 'proxy-workbench-9.9.9-1.aarch64.rpm')):
                marker.write_bytes(packages.content(app(self.base / f'{kind}-{machine}'), kind)[f'{packages.HOME}/{launcher.INSTALLED}'][0])
                with patch.object(os, 'uname', return_value=SimpleNamespace(machine=machine)):
                    place = self_install.detect()
                self.assertEqual((place.kind, place.target, place.file('9.9.9')), (kind, self.program, name))
            marker.write_text('arch package')
            self.assertEqual(self_install.detect(), self_install.Installation('other'))

    def test_the_checked_file_opens_in_the_installer_of_the_system(self):
        from proxy_workbench.desktop.updates import self_update
        with patch.object(self_update, 'sys', SimpleNamespace(platform='linux')), patch.object(self_update.subprocess, 'Popen') as opened:
            for name, shown in (('a_1_amd64.deb', 'a_1_amd64.deb'), ('a-1-1.x86_64.rpm', 'a-1-1.x86_64.rpm'), ('a.AppImage', '')):
                self_update.open_file(self.base / name)
                self.assertEqual(opened.call_args.args[0], ['xdg-open', str(self.base / shown)])

    def test_the_way_back_after_a_power_cut(self):
        from proxy_workbench.network import linux_next_login
        with patch.object(linux_next_login, 'main', return_value=0) as back, patch.dict(os.environ, {'HOME': str(self.base)}, clear=True):
            self.assertEqual(launcher.frozen_main(['--restore-system-proxy', '--data', '/a']), 0)
            back.assert_called_once_with(['--restore-system-proxy', '--data', '/a'])
            self.assertEqual(os.environ['HOME'], str(self.base))

    def test_an_appimage_reads_the_record_in_its_own_profile(self):
        from proxy_workbench.desktop.updates import portable_profile
        from proxy_workbench.network import linux_next_login
        (self.folder / launcher.INSTALLED).unlink()
        image, seen = self.base / 'Workbench.AppImage', []
        image.touch()
        profile = self.base / 'Workbench.AppImage.profile'
        for flavor in (False, True):
            with self.subTest(gnome=flavor), patch.object(launcher, 'GNOME_FLAVOR', flavor), \
                    patch.object(launcher, '_gnome_config', return_value=None), patch.dict(portable_profile.login, clear=True), \
                    patch.object(linux_next_login, 'main', side_effect=lambda argv: seen.append(
                        (os.environ['HOME'], os.environ.get('GSETTINGS_BACKEND'), portable_profile.login['HOME'])) or 0), \
                    patch.dict(os.environ, {'HOME': '/home/person', 'APPDIR': str(self.folder), 'APPIMAGE': str(image)}, clear=True):
                self.assertEqual(launcher.frozen_main(['--restore-system-proxy']), 0)
                self.assertEqual(seen.pop(), (str(profile / 'data/home'), 'memory' if flavor else None, '/home/person'))
        profile.symlink_to(self.base)
        with patch.object(linux_next_login, 'main') as back, patch.object(portable_profile, 'failure', return_value=2), \
                patch.dict(os.environ, {'HOME': '/home/person', 'APPDIR': str(self.folder), 'APPIMAGE': str(image)}, clear=True):
            self.assertEqual(launcher.frozen_main(['--restore-system-proxy']), 2)
            back.assert_not_called()


@unittest.skipUnless(os.name == 'posix', 'POSIX permissions')
class Portable(Folder):
    def test_a_copy_from_the_sources_keeps_its_compiled_files_apart(self):
        """The second start needs no compiling, and the bundle passes its own check afterwards."""
        bundle = self.base / 'copy'
        receipt = portable_builder.build(bundle)
        with patch.dict(os.environ):
            os.environ.pop('PYTHONDONTWRITEBYTECODE', None)
            env = launcher.portable_environment(bundle)
        cache = bundle / 'portable/data/cache/python'
        self.assertEqual((env['PYTHONPYCACHEPREFIX'], cache.stat().st_mode & 0o777), (str(cache), 0o700))
        subprocess.run([sys.executable, '-c', 'import proxy_workbench.base.paths'], env=env, cwd='/', check=True, timeout=60)
        self.assertTrue(list(cache.rglob('paths.*.pyc')))
        self.assertEqual(list((bundle / 'proxy_workbench').rglob('*.pyc')), [])
        self.assertEqual(launcher.verify_bundle(bundle, receipt['manifest_sha256'])['manifest_sha256'], receipt['manifest_sha256'])


if __name__ == '__main__':
    unittest.main()
