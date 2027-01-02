"""Run the published installers against a disposable, loopback-only release."""
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import os
from pathlib import Path
import plistlib
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
import uuid
import zipfile

from proxy_workbench.base.branding import PRODUCT_NAME, PRODUCT_VERSION
from proxy_workbench.delivery import release_provenance as release
from proxy_workbench.desktop.updates import self_install


ROOT = Path(__file__).resolve().parents[2]
SH = (ROOT / 'docs/install.sh').read_text(encoding='utf-8')
PS_FILE = (ROOT / 'docs/install.ps1').read_bytes()
PS = PS_FILE.decode('utf-8-sig').replace('\r\n', '\n')
GUIDE = (ROOT / 'docs/start/connect.md').read_text(encoding='utf-8')
RELEASES = f'https://github.com/{release.REPOSITORY}/releases'
VERSION = '4.2.0'
LATEST = '/latest/download/SHA256SUMS'
#: Stands behind the header of a fake program, and the command `stand-in` of the tests runs it.
PROGRAM = f'''
if [ "$1" = --version ]; then
    if [ -n "${{START_ERROR:-}}" ]; then echo "$START_ERROR" >&2; exit 1; fi
    echo '{PRODUCT_NAME} VERSION'
    exit 0
fi
echo "$PROXY_WORKBENCH_LANG $*" >> "$TMPDIR/undo.log"
exit "${{UNDO_STATUS:-0}}"
'''


def image(arch='x86_64', version=VERSION):
    cpu = {'x86_64': 62, 'arm64': 183}[arch]
    return (b'\x7fELF\x02\x01\x01\0AI\x02' + bytes(7) + struct.pack('<H', cpu)
            + PROGRAM.replace('VERSION', version).encode())


def mac_archive(arch, version=VERSION):
    contents = 'Proxy Workbench.app/Contents/'
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        archive.writestr(contents + 'Info.plist', plistlib.dumps(dict(CFBundleIdentifier='org.proxyworkbench.app')))
        exe = zipfile.ZipInfo(contents + 'MacOS/Proxy Workbench')
        exe.external_attr = 0o100755 << 16
        cpu = {'x86_64': 0x1000007, 'arm64': 0x100000c}[arch]
        archive.writestr(exe, struct.pack('<8I', 0xfeedfacf, cpu, 0, 2, 0, 0, 0, 0)
                         + PROGRAM.replace('VERSION', version).encode())
    return data.getvalue()


class Releases(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=os.name == 'nt')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / 'Test Home'
        self.home.mkdir()
        self.env = os.environ.copy()
        for key in ('PW_DRY_RUN', 'PW_VERSION', 'PW_UNINSTALL', 'XDG_DATA_HOME', 'LC_MESSAGES', 'LC_ALL'):
            self.env.pop(key, None)
        self.env.update(HOME=str(self.home), LANG='C', TMPDIR=tmp.name, TMP=tmp.name, TEMP=tmp.name)
        self.files = {}
        self.requests = []
        self.cut = None
        self.publish(release.appimage_name(VERSION, 'x86_64'), image())

        class Handler(BaseHTTPRequestHandler):
            def log_message(handler, *args):
                pass

            def do_GET(handler):
                self.requests.append(handler.path)
                if handler.path not in self.files:
                    handler.send_error(404)
                    return
                body = self.files[handler.path]
                handler.send_response(200)
                # GitHub says the same about a release file and about our .ps1, and names no charset.
                handler.send_header('Content-Type', 'application/octet-stream')
                handler.send_header('Content-Length', str(len(body)))
                handler.end_headers()
                handler.wfile.write(body[:len(body) // 2] if handler.path == self.cut else body)

        server = HTTPServer(('127.0.0.1', 0), Handler)
        self.addCleanup(server.server_close)
        self.url = f'http://127.0.0.1:{server.server_port}'
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02})
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)

    def publish(self, name, content, version=VERSION):
        self.assertIn(name, release.asset_names('v' + version))
        base = f'/download/v{version}/'
        self.asset = base + name
        sums = release.checksum_bytes({name: hashlib.sha256(content).hexdigest(), name + '.sha256': '0' * 64})
        self.files[base + release.INDEX] = self.files[LATEST] = sums
        self.files[self.asset] = content


@unittest.skipIf(os.name == 'nt', 'POSIX shell')
class Shell(Releases):
    def setUp(self):
        super().setUp()
        self.bin = self.home / '.local/bin'
        self.target = self.bin / 'proxy-workbench'
        self.menu = self.home / '.local/share/applications/proxy-workbench.desktop'
        self.env.update(PATH=str(self.root) + os.pathsep + os.environ['PATH'], SYSTEM='Linux', CPU='x86_64')
        for name, body in {
            'uname': 'case "$1" in -s) echo "$SYSTEM";; -m) echo "$CPU";; *) exit 2;; esac',
            'sysctl': 'echo "${ROSETTA:-0}"',
            'pgrep': 'exit "${RUNNING_STATUS:-1}"',
            'getconf': 'case "$1" in LONG_BIT) echo "${BITS:-64}";; *) [ -z "${MUSL:-}" ] && echo glibc 2.39;; esac',
            # No system starts a fake program, so this does it.
            'stand-in': 'if [ "$1" = timeout ]; then shift 2; fi\nprogram=$1\nshift\n[ -x "$program" ] || exit 126\n'
                        'tail -n +2 "$program" > "$TMPDIR/running"\nexec sh "$TMPDIR/running" "$@"',
        }.items():
            self.command(name, body)
        self.log = self.root / 'undo.log'
        self.script = SH
        for old, new in ((RELEASES, self.url), ("'=https'", "'=http'"),
                         ('run() { "$@" </dev/null; }', 'run() { stand-in "$@" </dev/null; }')):
            self.assertIn(old, self.script)
            self.script = self.script.replace(old, new)

    def command(self, name, body):
        file = self.root / name
        file.write_text('#!/bin/sh\n' + body + '\n', encoding='utf-8')
        file.chmod(0o700)

    def invoke(self, *args, error=False, script=None, **env):
        result = subprocess.run(['sh', '-s', '--', *args], input=(script or self.script).encode(),
                                cwd=self.root, env=self.env | env, capture_output=True, timeout=30)
        output = (result.stdout + result.stderr).decode()
        self.assertEqual(result.returncode != 0, error, output)
        self.assertFalse(list(self.bin.glob('.pw-install.*')))
        return output

    def test_latest_then_replace_and_uninstall_but_keep_profile(self):
        self.invoke()
        self.assertEqual(self.requests, [LATEST, self.asset])
        self.assertEqual(self.target.read_bytes(), image())
        self.assertTrue(os.access(self.target, os.X_OK))
        self.assertIn(f'Exec="{self.target}"', self.menu.read_text())
        data = self.bin / 'proxy-workbench.profile/data'
        data.mkdir(parents=True)
        saved = data / 'saved'
        saved.write_bytes(b'keep')
        self.publish(release.appimage_name('4.3.0', 'x86_64'), image(version='4.3.0'), '4.3.0')
        self.invoke(PW_VERSION='v4.3.0')
        self.assertEqual(self.requests[-2:], ['/download/v4.3.0/SHA256SUMS', self.asset])
        self.assertEqual(self.target.read_bytes(), image(version='4.3.0'))
        self.assertIn(str(data), self.invoke('--uninstall'))
        self.assertFalse(self.menu.exists())
        self.assertEqual(list(self.bin.iterdir()), [data.parent])
        self.assertEqual(saved.read_bytes(), b'keep')
        self.assertEqual(len(self.requests), 4)

    def update_itself(self, version, content=None):
        """What the app does with its own AppImage after a day, with its own code."""
        download = self.root / 'download'
        download.write_bytes(image(version=version) if content is None else content)
        place = self_install.Installation('appimage', self.target, 'linux-x86_64.AppImage')
        with patch.object(self_install, 'answers', return_value=True):
            self_install.Exchange(place, version).apply(download)
        self.assertEqual(self.target.read_bytes(), download.read_bytes())

    def test_an_update_by_the_app_itself_is_still_ours(self):
        self.invoke()
        self.publish(release.appimage_name('4.3.0', 'x86_64'), image(version='4.3.0'), '4.3.0')
        self.update_itself('4.3.0')
        self.publish(release.appimage_name('4.4.0', 'x86_64'), image(version='4.4.0'), '4.4.0')
        self.assertIn('Installed', self.invoke())
        self.assertEqual(self.target.read_bytes(), image(version='4.4.0'))
        self.publish(release.appimage_name('4.5.0', 'x86_64'), image(version='4.5.0'), '4.5.0')
        self.update_itself('4.5.0')
        self.assertTrue((self.bin / '.proxy-workbench.update/old/proxy-workbench').is_file())
        self.invoke('--uninstall')
        self.assertFalse(self.menu.exists())
        self.assertEqual(list(self.bin.iterdir()), [])      # The version before the update went too.

    def test_a_file_that_no_release_lists_stays(self):
        self.invoke()
        self.publish(release.appimage_name('4.3.0', 'x86_64'), image(version='4.3.0'), '4.3.0')
        own = image(version='4.3.0') + b'built by somebody'
        self.update_itself('4.3.0', own)
        for args in ((), ('--uninstall',)):
            self.assertIn('not from this installer', self.invoke(*args, error=True))
        del self.files['/download/v4.3.0/SHA256SUMS']
        self.assertIn('GitHub does not answer', self.invoke('--uninstall', error=True))
        self.assertEqual(self.target.read_bytes(), own)
        self.assertTrue(self.menu.exists())

    def test_removal_gives_the_settings_back_first_or_does_not_happen(self):
        self.invoke()
        (self.bin / 'proxy-workbench.profile/data').mkdir(parents=True)
        before = sorted(self.bin.iterdir())
        said = self.invoke('--uninstall', error=True, UNDO_STATUS='1', LANG='ru_RU.UTF-8')
        self.assertIn('Программа осталась на месте', said)
        self.assertIn('remove-the-app.ru.html', said)
        self.assertIn('The app stays', self.invoke('--uninstall', error=True, UNDO_STATUS='1'))
        self.assertEqual(sorted(self.bin.iterdir()), before)
        self.assertEqual(self.target.read_bytes(), image())
        self.assertTrue(self.menu.exists())
        self.invoke('--uninstall')
        self.assertFalse(self.target.exists())
        self.assertEqual(self.log.read_text().splitlines(),
                         ['ru unblock undo --yes', 'en unblock undo --yes', 'en unblock undo --yes'])

    def test_a_copy_that_was_never_opened_has_nothing_to_give_back(self):
        self.invoke()
        self.invoke('--uninstall', UNDO_STATUS='1')
        self.assertEqual(list(self.bin.iterdir()), [])
        self.assertFalse(self.log.exists())

    def test_the_mount_of_our_own_start_may_live_a_moment_longer(self):
        self.invoke()
        (self.bin / 'proxy-workbench.profile/data').mkdir(parents=True)
        self.command('sleep', 'echo "$1" >> slept')
        self.command('pgrep', 'echo x >> checks\n[ "$(wc -l < checks)" -eq 2 ]')
        self.invoke('--uninstall')
        self.assertFalse(self.target.exists())
        self.assertEqual((self.root / 'slept').read_text().split(), ['1'])

    def test_program_or_menu_entry_deleted_by_hand(self):
        self.invoke()
        self.target.unlink()
        self.invoke()
        self.assertEqual(self.target.read_bytes(), image())
        self.menu.unlink()
        self.invoke()
        self.assertTrue(self.menu.is_file())
        self.target.unlink()
        self.assertIn('already deleted', self.invoke('--uninstall'))
        self.assertEqual(list(self.bin.iterdir()), [])
        self.assertFalse(self.menu.exists())

    def test_installed_is_said_only_about_a_program_that_starts(self):
        mount = 'fuse: failed to exec fusermount3\nCannot mount AppImage, please check your FUSE setup.'
        cases = (
            (dict(BITS='32'), mount, '64-bit edition', '64-битный вариант'),
            (dict(MUSL='1'), mount, 'download.html#docker', 'download.ru.html#docker'),
            ({}, mount, 'sudo apt install fuse3', 'sudo apt install fuse3'),
            ({}, "libc.so.6: version `GLIBC_2.35' not found", 'too old', 'слишком старый'),
            ({}, 'Permission refused', 'Permission refused\nNothing was installed. The app does not start', 'Она не запускается'),
        )
        for old in (False, True):
            if old:
                self.invoke()
                self.publish(release.appimage_name(VERSION, 'x86_64'), image() + b'new')
            for env, error, english, russian in cases:
                with self.subTest(error=error, old=old, **env):
                    said = self.invoke(error=True, START_ERROR=error, **env)
                    self.assertIn(english, said)
                    self.assertIn('Nothing was installed', said)
                    self.assertNotIn('Installed', said)
                    said = self.invoke(error=True, START_ERROR=error, LANG='ru_RU.UTF-8', **env)
                    self.assertIn(russian, said)
                    self.assertIn('Программа не установлена', said)
                    self.assertEqual([self.target.exists(), self.menu.exists()], [old, old])
        self.assertEqual(self.target.read_bytes(), image())

    def test_a_program_that_names_another_version_is_not_installed(self):
        self.publish(release.appimage_name(VERSION, 'x86_64'), image(version='4.2.01'))
        self.assertIn('does not start', self.invoke(error=True))
        self.assertFalse(self.target.exists())

    def test_the_real_program_answers_in_the_expected_words(self):
        done = subprocess.run([sys.executable, '-m', 'proxy_workbench', '--version'], cwd=ROOT, capture_output=True,
                              text=True, timeout=60)
        self.assertEqual(done.stdout.splitlines(), [f'{PRODUCT_NAME} {PRODUCT_VERSION}'], done.stderr)
        self.assertIn(f"s/^{PRODUCT_NAME} //p", SH)

    def test_arm_and_custom_menu_folder(self):
        self.publish(release.appimage_name(VERSION, 'arm64'), image('arm64'))
        share = self.home / 'my data'
        self.invoke(CPU='aarch64', XDG_DATA_HOME=str(share), PW_VERSION=VERSION)
        self.assertEqual(self.target.read_bytes(), image('arm64'))
        self.assertTrue((share / 'applications' / self.menu.name).is_file())

    def test_bad_checksum_and_short_transfer_leave_old_file(self):
        self.invoke()
        self.files[self.asset] += b'broken'
        self.assertIn('checksum does not match', self.invoke(error=True))
        self.assertIn('Контрольная сумма', self.invoke(error=True, LANG='ru_RU.UTF-8'))
        self.cut = self.asset
        self.assertIn('Download failed', self.invoke(error=True))
        self.assertEqual(self.target.read_bytes(), image())
        self.invoke('--uninstall')

    def test_missing_release_and_ambiguous_or_unrelated_index(self):
        index = self.files.pop(LATEST)
        self.assertIn('Cannot download', self.invoke(error=True))
        for bad in (index + index, index.replace(b'x86_64', b'arm64'), index.replace(b'4.2.0', b'../..')):
            self.files[LATEST] = bad
            self.assertIn('matching file', self.invoke(error=True))
        self.assertEqual(self.requests, [LATEST] * 4)
        self.assertFalse(self.target.exists())

    def test_wrong_binary_even_with_correct_hash(self):
        for body in (b'not an app', image('arm64')):
            self.publish(release.appimage_name(VERSION, 'x86_64'), body)
            self.assertIn('matching file', self.invoke(error=True))
            self.assertFalse(self.target.exists())

    def test_dry_run_unsupported_machine_bad_version_and_truncated_script(self):
        for system, cpu, name in (('Linux', 'x86_64', 'linux-x86_64.AppImage'), ('Linux', 'arm64', 'linux-arm64.AppImage'),
                                  ('Darwin', 'arm64', 'macos-arm64.zip'), ('Darwin', 'x86_64', 'macos-x86_64.zip')):
            asset = f'proxy-workbench-{VERSION}-{name}'
            self.assertIn(asset, release.asset_names('v' + VERSION))
            self.assertIn(asset, self.invoke(PW_DRY_RUN='1', SYSTEM=system, CPU=cpu, PW_VERSION=VERSION))
        self.assertIn('macos-arm64', self.invoke(PW_DRY_RUN='1', SYSTEM='Darwin', ROSETTA='1'))
        self.invoke('--uninstall', PW_DRY_RUN='1')
        self.invoke(error=True, CPU='mips')
        self.invoke(error=True, SYSTEM='FreeBSD')
        self.invoke(error=True, PW_VERSION='../123')
        self.invoke(error=True, script=self.script[:len(self.script) // 2])
        self.invoke(script=self.script.rstrip().rsplit('\n', 1)[0])
        self.assertEqual(self.requests, [])
        self.assertEqual(list(self.home.iterdir()), [])

    def test_busy_or_unable_to_check(self):
        self.invoke()
        for status in ('0', '2'):
            self.invoke(error=True, RUNNING_STATUS=status)
            self.invoke('--uninstall', error=True, RUNNING_STATUS=status)
        self.assertEqual(self.target.read_bytes(), image())
        self.assertEqual(self.requests, [LATEST, self.asset])

    def test_program_started_during_download(self):
        self.invoke()
        self.command('pgrep', 'if [ -e checked ]; then exit 0; fi\ntouch checked\nexit 1')
        self.publish(release.appimage_name(VERSION, 'x86_64'), image() + b'new')
        self.assertIn('Quit Proxy Workbench', self.invoke(error=True))
        self.assertEqual(self.requests, [LATEST, self.asset] * 2)
        self.assertEqual(self.target.read_bytes(), image())

    def test_cannot_move_new_file_back_to_original_name(self):
        self.invoke()
        self.publish(release.appimage_name(VERSION, 'x86_64'), image() + b'new')
        self.command('mv', 'case "$1" in */file) exit 1;; esac\nexec /bin/mv "$@"')
        self.invoke(error=True)
        self.assertEqual(self.target.read_bytes(), image())
        self.invoke('--uninstall')
        self.assertFalse(self.menu.exists())

    def test_foreign_binary_menu_symlink_or_changed_installation(self):
        self.bin.mkdir(parents=True)
        self.menu.parent.mkdir(parents=True)
        for file in (self.menu, self.target):
            file.write_bytes(b'keep')
            self.invoke(error=True)
            self.invoke('--uninstall', error=True)
            self.assertEqual(file.read_bytes(), b'keep')
            file.unlink()
        self.target.symlink_to(self.home / 'absent')
        self.invoke(error=True)
        self.assertTrue(self.target.is_symlink())
        self.target.unlink()
        self.assertEqual(self.requests, [])
        self.invoke()
        for file in (self.menu, self.target):
            original = file.read_bytes()
            file.write_bytes(b'changed')
            self.invoke('--uninstall', error=True)
            self.invoke(error=True)
            self.assertEqual(file.read_bytes(), b'changed')
            file.write_bytes(original)

    @unittest.skipUnless(sys.platform == 'darwin', 'macOS archive tools')
    def test_mac_bundle_and_foreign_addition(self):
        self.env.update(SYSTEM='Darwin', CPU='arm64')
        app = self.home / 'Applications/Proxy Workbench.app'
        asset = f'proxy-workbench-{VERSION}-macos-arm64.zip'
        self.publish(asset, mac_archive('x86_64'))
        self.invoke(error=True)
        self.assertFalse(app.exists())
        self.publish(asset, mac_archive('arm64'))
        self.assertIn('download-warnings.ru.html', self.invoke(LANG='ru'))
        self.assertTrue((app / 'Contents/MacOS/Proxy Workbench').is_file())
        addition = app / 'keep'
        addition.touch()
        self.invoke('--uninstall', error=True)
        addition.unlink()
        self.invoke('--uninstall', error=True, UNDO_STATUS='1')
        self.assertTrue(app.exists())
        self.assertIn('Library/Application Support/proxy-workbench', self.invoke('--uninstall'))
        self.assertFalse(app.exists())
        self.assertEqual(self.log.read_text().splitlines(), ['en unblock undo --yes'] * 2)

    @unittest.skipUnless(sys.platform == 'darwin' and shutil.which('codesign'), 'macOS signatures')
    def test_mac_bundle_replaced_by_an_update(self):
        self.env.update(SYSTEM='Darwin', CPU='arm64')
        self.publish(f'proxy-workbench-{VERSION}-macos-arm64.zip', mac_archive('arm64'))
        self.invoke()
        app = self.home / 'Applications/Proxy Workbench.app'
        for name in ('org.example.other', 'org.proxyworkbench.app'):
            shutil.rmtree(app)
            program = app / 'Contents/MacOS/Proxy Workbench'
            program.parent.mkdir(parents=True)
            program.write_text('#!/bin/sh' + PROGRAM.replace('VERSION', '4.3.0'), encoding='utf-8')
            program.chmod(0o755)
            (app / 'Contents/Info.plist').write_bytes(plistlib.dumps(dict(
                CFBundleIdentifier=name, CFBundleExecutable=program.name, CFBundlePackageType='APPL')))
            subprocess.run(['codesign', '--force', '--sign', '-', app], check=True, capture_output=True, timeout=60)
            if name == 'org.example.other':
                self.invoke('--uninstall', error=True)
        addition = app / 'keep'
        addition.touch()
        self.assertIn('not from this installer', self.invoke('--uninstall', error=True))
        addition.unlink()
        self.assertIn('Installed', self.invoke())
        self.assertNotEqual(program.read_bytes()[:2], b'#!')
        self.invoke('--uninstall')
        self.assertFalse(app.exists())


class PowerShell(unittest.TestCase):
    def test_any_powershell_reads_the_file_right_without_a_charset(self):
        # 5.1 takes the bytes of the website for Latin-1. A mark at the beginning becomes a command, and Cyrillic noise.
        self.assertTrue(PS_FILE.isascii())
        self.assertTrue(PS_FILE.startswith(b'# Windows PowerShell'))

    def test_each_message_has_its_russian_text(self):
        # To write one: ''.join(c if c.isascii() else f'\\u{ord(c):04x}' for c in text)
        found = re.findall(r"Message '([^']+)' '([^']+)'", PS)
        self.assertEqual(len(found), len(re.findall(r'(?<!function )Message ', PS)))
        for english, russian in found:
            decoded = re.sub(r'\\u([0-9a-f]{4})', lambda code: chr(int(code[1], 16)), russian)
            with self.subTest(english=english):
                self.assertNotIn('\\', decoded)
                self.assertRegex(decoded, '[а-яё]{3}')
                self.assertCountEqual(re.findall(r'\{\d\}', english), re.findall(r'\{\d\}', decoded))

    def test_no_parameter_hides_a_variable_that_the_function_reads(self):
        # `$Russian` of the function and `$russian` of the script were one name, so everybody got Russian.
        parameters = {name.lower() for row in re.findall(r'function [\w-]+\(([^)]*)\)', PS)
                      for name in re.findall(r'\$(\w+)', row)}
        variables = {name.lower() for name in re.findall(r'\$(\w+) = ', PS)}
        self.assertTrue(parameters and variables)
        self.assertEqual(parameters & variables, set())

    def test_fields_that_inno_setup_fills_with_spaces(self):
        fields = re.findall(r'.*\.Product(?:Name|Version).*', PS)
        self.assertEqual(len(fields), 3)
        for line in fields:
            self.assertRegex(line, r'\(\[string\]\$[\w.]+\.Product\w+\)\.Trim\(\) -c?ne ')

    def test_settings_come_back_before_the_uninstaller_starts(self):
        self.assertLess(PS.index("'unblock undo --yes'"), PS.index('$back.ExitCode -ne 0'))
        self.assertLess(PS.index('$back.ExitCode -ne 0'), PS.index('$program = $uninstaller'))
        self.assertLess(PS.index('$program = $uninstaller'), PS.index('Start-Process -FilePath $program'))

    def test_per_user_only_and_verified_before_start(self):
        self.assertNotRegex(PS.lower(), r'runas|#requires|set-executionpolicy|add-mppreference|start-bitstransfer|invoke-expression')
        self.assertIn(RELEASES, PS)
        self.assertIn('HKCU:', PS)
        self.assertIn('SHA256SUMS', PS)
        self.assertIn('-Algorithm SHA256', PS)
        self.assertLess(PS.index('Get-FileHash'), PS.index('$actual -ne $expected'))
        self.assertLess(PS.index('$actual -ne $expected'), PS.index('Start-Process -FilePath $program'))
        self.assertEqual(re.findall(r'Start-Process -FilePath (\S+)', PS), ['(Join-Path', '$program'])
        self.assertTrue(PS.rstrip().endswith('}\nInstall-ProxyWorkbench'))
        x64, arm = PS.split("$suffixes = @('")[1].split("'")[0], PS.split("{ $suffixes = @('")[1].split("'")[0]
        self.assertIn(f'proxy-workbench-{VERSION}-{x64}', release.asset_names('v' + VERSION, ['windows-x64']))
        self.assertIn(f'proxy-workbench-4.8.0-{arm}', release.asset_names('v4.8.0', ['windows-arm64']))
        self.assertIn('.'.join(map(str, release.WINDOWS_ARM_MIN_VERSION)), PS)
        self.assertIn('"proxy-workbench-$selected-$suffix"', PS)
        installer = (ROOT / 'packaging/windows-installer.iss').read_text(encoding='utf-8')
        self.assertIn('PrivilegesRequired=lowest', installer)
        self.assertIn(installer.split('AppId={')[1].splitlines()[0] + '_is1', PS)


#: Setup, both programs and the uninstaller in one. It writes down how it was called.
FAKE = r"""
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
[assembly: AssemblyProduct("PRODUCT")]
[assembly: AssemblyInformationalVersion("VERSION")]
class Fake {
    static int Main(string[] args) {
        string me = Process.GetCurrentProcess().MainModule.FileName;
        string name = Path.GetFileName(me);
        File.AppendAllText(Environment.GetEnvironmentVariable("PW_TEST_LOG"), name + "|" + string.Join("|", args) + "\n");
        if (name.EndsWith("-setup.exe")) {
            foreach (string arg in args) if (arg.StartsWith("/DIR=")) {
                Directory.CreateDirectory(arg.Substring(5));
                foreach (string file in new[] {"proxy-workbench-gui.exe", "proxy-workbench-cli.exe", "unins000.exe"})
                    File.Copy(me, Path.Combine(arg.Substring(5), file), true);
            }
        }
        return name == "proxy-workbench-cli.exe" ? int.Parse(Environment.GetEnvironmentVariable("UNDO_STATUS") ?? "0") : 0;
    }
}
"""


@unittest.skipUnless(os.name == 'nt', 'Windows PowerShell')
class Windows(Releases):
    """The command of the guide in the real shells, against a release whose setup looks like one of Inno Setup."""

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(folder.cleanup)
        # This compiler is a part of every Windows.
        compiler = Path(os.environ['SystemRoot'], r'Microsoft.NET\Framework64\v4.0.30319\csc.exe')
        cls.setups = {}
        for version in (VERSION, '4.3.0'):
            source, exe = Path(folder.name, version + '.cs'), Path(folder.name, version + '.exe')
            # Inno Setup writes both texts over places of 60 and 50 spaces and leaves the rest.
            source.write_text(FAKE.replace('PRODUCT', PRODUCT_NAME.ljust(60)).replace('VERSION', version.ljust(50)),
                              encoding='utf-8')
            done = subprocess.run([compiler, '/nologo', '/target:winexe', f'/out:{exe}', source],
                                  capture_output=True, timeout=120)
            if done.returncode:
                raise RuntimeError(done.stdout.decode(errors='replace'))
            cls.setups[version] = exe.read_bytes()

    def setUp(self):
        super().setUp()
        import winreg
        self.folder = self.home / r'Programs\Proxy Workbench'
        self.log, self.said = self.root / 'calls.log', self.root / 'said.txt'
        self.env.pop('PSMODULEPATH', None)      # Of the shell that runs the tests, the other one cannot load from there.
        self.env.update(LOCALAPPDATA=str(self.home), PROCESSOR_ARCHITEW6432='AMD64', PW_TEST_LOG=str(self.log),
                        PW_TEST_SAID=str(self.said))
        self.command = re.search(r'(?m)^irm .+ \| iex$', GUIDE)[0].replace('https://proxyworkbench.com', self.url)
        # A real copy that is registered on this PC takes no part.
        self.key = 'Software\\proxy-workbench-test-' + uuid.uuid4().hex
        self.registered = self.key + '\\' + re.search(r'\{[0-9A-F-]+\}_is1', PS)[0]
        script = PS_FILE
        for old, new in ((RELEASES, self.url),
                         (r'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall', 'HKCU:\\' + self.key)):
            self.assertEqual(script.count(old.encode()), 1)
            script = script.replace(old.encode(), new.encode())
        self.files['/install.ps1'] = script
        self.offer(VERSION)

        def forget():
            for key in (self.registered, self.key):
                try:
                    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
                except FileNotFoundError:
                    pass
        self.addCleanup(forget)

    def shells(self):
        """5.1 is on every Windows, 7 only where somebody has installed it."""
        return [shell for shell in ('powershell.exe', 'pwsh.exe') if shell == 'powershell.exe' or shutil.which(shell)]

    def offer(self, version, content=None):
        self.publish(f'proxy-workbench-{version}-windows-x64-setup.exe', content or self.setups[version], version)

    def register(self):
        import winreg
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, self.registered) as key:
            for name, value in (('Publisher', 'Proxy Workbench contributors'), ('InstallLocation', f'{self.folder}\\'),
                                ('UninstallString', f'"{self.folder}\\unins000.exe"')):
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)

    def run_shell(self, shell, command, **env):
        done = subprocess.run([shell, '-NoProfile', '-NonInteractive', '-Command', command], env=self.env | env,
                              cwd=self.root, capture_output=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr.decode(errors='replace'))
        return done.stdout.decode(errors='replace')

    def invoke(self, shell, language='en-US', error=False, **env):
        """The lines that a person sees, through a file: a pipe has the code page of the computer."""
        culture = (f"function Get-UICulture {{ [Globalization.CultureInfo]::GetCultureInfo('{language}') }}; "
                   if language else '')
        self.said.unlink(missing_ok=True)
        self.requests.clear()
        self.log.write_text('', encoding='utf-8')
        self.run_shell(shell, culture + '& { try { ' + self.command + " } catch { 'FAILED ' + $_.Exception.Message } } "
                       '*>&1 | Out-File -Encoding utf8 -Width 4096 -LiteralPath $env:PW_TEST_SAID', **env)
        lines = self.said.read_text(encoding='utf-8-sig').splitlines()
        self.assertEqual(any(line.startswith('FAILED ') for line in lines), error, lines)
        self.assertEqual(len(lines), 1 + error, lines)      # Nothing but the plan and the reason, no error of the shell.
        self.assertEqual([item for item in self.root.iterdir() if item.is_dir()], [self.home])
        return '\n'.join(lines)

    def calls(self):
        return self.log.read_text(encoding='utf-8').splitlines()

    def test_the_plan_is_in_the_language_of_windows(self):
        for shell in self.shells():
            with self.subTest(shell=shell):
                for language, words in (('en-US', 'Check SHA256SUMS for '), ('de-DE', 'Check SHA256SUMS for '),
                                        ('ru-RU', 'Сверка с SHA256SUMS для '), (None, 'SHA256SUMS')):
                    said = self.invoke(shell, language, PW_DRY_RUN='1', PW_VERSION=VERSION)
                    self.assertIn(words, said)
                    self.assertIn(self.asset, said)
                    self.assertEqual(self.requests, ['/install.ps1'])
                self.assertIn('Возврат настроек Windows', self.invoke(shell, 'ru-RU', PW_DRY_RUN='1', PW_UNINSTALL='1'))
                self.assertEqual(self.calls(), [])
        self.assertFalse(self.folder.exists())

    def test_install_update_and_remove(self):
        options = (r'/SILENT|/NORESTART|/NOCLOSEAPPLICATIONS|/MERGETASKS=!addtopath,!desktopicon|/DIR=' + str(self.folder))
        sample = self.root / 'sample.exe'
        sample.write_bytes(self.setups[VERSION])
        for shell in self.shells():
            with self.subTest(shell=shell):
                # The stand-in is worth something only if Windows reads the spaces.
                self.assertEqual(self.run_shell(shell, '(Get-Item sample.exe).VersionInfo | ForEach-Object { '
                                                       '$_.ProductName.Length; $_.ProductVersion.Length }').split(), ['60', '50'])
                self.offer(VERSION)
                self.invoke(shell)
                self.assertEqual(self.requests, ['/install.ps1', LATEST, self.asset])
                self.assertEqual(self.calls(), [f'proxy-workbench-{VERSION}-windows-x64-setup.exe|{options}'])
                self.register()
                self.offer('4.3.0')
                self.invoke(shell, PW_VERSION='v4.3.0')
                self.assertEqual(self.calls(), [f'proxy-workbench-4.3.0-windows-x64-setup.exe|{options}'])

                undo = 'proxy-workbench-cli.exe|unblock|undo|--yes'
                for language, words in (('en-US', 'The app stays'), ('ru-RU', 'Программа осталась на месте')):
                    self.assertIn(words, self.invoke(shell, language, error=True, PW_UNINSTALL='1', UNDO_STATUS='1'))
                    self.assertEqual(self.calls(), [undo])
                self.invoke(shell, PW_UNINSTALL='1')
                self.assertEqual(self.calls(), [undo, 'unins000.exe|/SILENT|/NORESTART'])
                self.assertEqual(self.requests, ['/install.ps1'])
                shutil.rmtree(self.folder)
                import winreg
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, self.registered)

    def test_a_computer_with_an_arm_processor_gets_its_own_file(self):
        if sys.getwindowsversion().build < 22000:
            self.skipTest('Windows 10 on ARM does not run the x64 file, so the command stops there')
        arm, x64 = (f'proxy-workbench-4.8.0-windows-{arch}-setup.exe' for arch in ('arm64', 'x64'))
        for shell in self.shells():
            with self.subTest(shell=shell):
                for version, name in (('4.8.0', arm), ('4.7.0', x64.replace('4.8.0', '4.7.0'))):
                    self.assertIn(name, self.invoke(shell, PW_DRY_RUN='1', PW_VERSION=version, PROCESSOR_ARCHITEW6432='ARM64'))
                # A release without the file for ARM: the other one runs there too.
                self.offer('4.3.0')
                self.invoke(shell, PROCESSOR_ARCHITEW6432='ARM64')
                self.assertEqual([line.partition('|')[0] for line in self.calls()], ['proxy-workbench-4.3.0-windows-x64-setup.exe'])
                shutil.rmtree(self.folder)

    def test_a_wrong_file_is_never_started(self):
        for shell in self.shells():
            with self.subTest(shell=shell):
                self.offer(VERSION)
                self.files[self.asset] += b'corrupt'
                self.assertIn('The checksum does not match', self.invoke(shell, error=True))
                self.assertIn('Контрольная сумма не совпала', self.invoke(shell, 'ru-RU', error=True))
                self.offer('4.3.0', self.setups[VERSION])       # Another version than its name says.
                self.assertIn('no matching installer', self.invoke(shell, error=True))
                self.assertEqual(self.calls(), [])
        self.assertFalse(self.folder.exists())
