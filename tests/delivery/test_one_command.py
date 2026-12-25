"""Run the published installers against a disposable, loopback-only release."""
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import io
import os
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
import zipfile

from proxy_workbench.delivery import release_provenance as release


ROOT = Path(__file__).resolve().parents[2]
SH = (ROOT / 'docs/install.sh').read_text(encoding='utf-8')
PS = (ROOT / 'docs/install.ps1').read_text(encoding='utf-8-sig')
RELEASES = f'https://github.com/{release.REPOSITORY}/releases'
VERSION = '4.2.0'
LATEST = '/latest/download/SHA256SUMS'


def image(arch='x86_64'):
    cpu = {'x86_64': 62, 'arm64': 183}[arch]
    return b'\x7fELF\x02\x01\x01\0AI\x02' + bytes(7) + struct.pack('<H', cpu) + b'fake payload'


def mac_archive(arch):
    contents = 'Proxy Workbench.app/Contents/'
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as archive:
        archive.writestr(contents + 'Info.plist', plistlib.dumps(dict(CFBundleIdentifier='org.proxyworkbench.app')))
        exe = zipfile.ZipInfo(contents + 'MacOS/Proxy Workbench')
        exe.external_attr = 0o100755 << 16
        cpu = {'x86_64': 0x1000007, 'arm64': 0x100000c}[arch]
        archive.writestr(exe, struct.pack('<8I', 0xfeedfacf, cpu, 0, 2, 0, 0, 0, 0))
    return data.getvalue()


class Releases(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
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
        }.items():
            self.command(name, body)
        self.assertIn(RELEASES, SH)
        self.script = SH.replace(RELEASES, self.url).replace("'=https'", "'=http'")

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
        self.publish(release.appimage_name('4.3.0', 'x86_64'), image() + b'new', '4.3.0')
        self.invoke(PW_VERSION='v4.3.0')
        self.assertEqual(self.requests[-2:], ['/download/v4.3.0/SHA256SUMS', self.asset])
        self.assertEqual(self.target.read_bytes(), image() + b'new')
        self.assertIn(str(data), self.invoke('--uninstall'))
        self.assertFalse(self.menu.exists())
        self.assertEqual(list(self.bin.iterdir()), [data.parent])
        self.assertEqual(saved.read_bytes(), b'keep')
        self.assertEqual(len(self.requests), 4)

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
        self.assertIn('Library/Application Support/proxy-workbench', self.invoke('--uninstall'))
        self.assertFalse(app.exists())


class PowerShell(unittest.TestCase):
    def test_per_user_only_and_verified_before_start(self):
        self.assertNotRegex(PS.lower(), r'runas|#requires|set-executionpolicy|add-mppreference|start-bitstransfer|invoke-expression')
        self.assertIn(RELEASES, PS)
        self.assertIn('HKCU:', PS)
        self.assertIn('SHA256SUMS', PS)
        self.assertIn('-Algorithm SHA256', PS)
        self.assertLess(PS.index('Get-FileHash'), PS.index('$actual -ne $expected'))
        self.assertLess(PS.index('$actual -ne $expected'), PS.index('Start-Process'))
        self.assertEqual(PS.count('Start-Process'), 1)
        self.assertTrue(PS.rstrip().endswith('}\nInstall-ProxyWorkbench'))
        suffix = PS.split("$suffix = '")[1].split("'")[0]
        self.assertIn(f'proxy-workbench-{VERSION}-{suffix}', release.asset_names('v' + VERSION, ['windows-x64']))
        self.assertIn('"proxy-workbench-$selected-$suffix"', PS)
        installer = (ROOT / 'packaging/windows-installer.iss').read_text(encoding='utf-8')
        self.assertIn('PrivilegesRequired=lowest', installer)
        self.assertIn(installer.split('AppId={')[1].splitlines()[0] + '_is1', PS)


@unittest.skipUnless(os.name == 'nt', 'Windows PowerShell')
class Windows(Releases):
    def test_real_powershell_preview_and_corrupt_download(self):
        self.assertIn(RELEASES, PS)
        # Do not depend on a real installation registered on this PC.
        script = PS.replace(RELEASES, self.url).replace('HKCU:', str(self.home))
        path = self.root / 'install.ps1'
        path.write_text(script, encoding='utf-8-sig')
        self.env.update(LOCALAPPDATA=str(self.home), PW_VERSION=VERSION, PROCESSOR_ARCHITEW6432='AMD64')
        asset = f'proxy-workbench-{VERSION}-windows-x64-setup.exe'
        self.publish(asset, b'not executable')
        self.files[self.asset] += b'corrupt'
        for shell in ('powershell.exe', 'pwsh.exe'):
            if shell == 'pwsh.exe' and not shutil.which(shell):
                continue
            for preview in ('1', '0'):
                result = subprocess.run([shell, '-NoProfile', '-NonInteractive', '-Command',
                                         'Get-Content -Raw -LiteralPath .\\install.ps1 | Invoke-Expression'],
                                        env=self.env | {'PW_DRY_RUN': preview}, cwd=self.root,
                                        capture_output=True, timeout=45)
                if preview == '1':
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn(asset.encode(), result.stdout)
                    self.assertFalse(self.requests)
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertEqual(self.requests, [f'/download/v{VERSION}/SHA256SUMS', self.asset])
                    self.requests.clear()
        self.assertFalse(list(self.home.iterdir()))
