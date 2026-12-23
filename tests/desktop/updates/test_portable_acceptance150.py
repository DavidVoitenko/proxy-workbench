"""Packaged entry points with local PE/AppImage fixtures, no native binaries."""
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.desktop import host as desktop
from proxy_workbench.desktop.updates import portable_profile
from tests.support.offline_guard import offline_network

ROOT = Path(__file__).resolve().parents[3]
with patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import build_portable as kit
    from tests.desktop.test_build_portable import component, pe, sha
    from tests.desktop.test_portable_diagnostics import snapshot


# Reproduce the freezer's entry contract in a new interpreter for every start.
# Restore the native platform for Python's own libraries (e.g. ssl). Stop the
# no-argument desktop launch at the host boundary, before sockets or a browser.
BOOT = """
import json, runpy, sys
from proxy_workbench import __main__ as app; from proxy_workbench.desktop import host as desktop
launcher, sys.executable = sys.argv[1:3]
sys.argv = [sys.executable, *sys.argv[3:]]
sys.frozen = True
native, launch = sys.platform, app.main
def dispatch(*args):
    sys.platform = native
    return launch(*args)
def capture(layout, argv):
    print(json.dumps(layout.as_dict()))
    raise SystemExit(0)
app.main = dispatch
desktop.DesktopHost = capture
if sys.executable.endswith('.exe'):
    sys.platform = 'win32'
runpy.run_path(launcher, run_name='__main__')
"""


class PortableAcceptance(unittest.TestCase):
    def setUp(self):
        attempts = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, attempts, [])
        self.addCleanup(attempts.collect_children)
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.first = self.work / 'Первая копия'
        self.second = self.work / 'Moved copy'
        self.home = self.work / 'host home'
        self.cwd = self.work / 'unrelated'
        for folder in (self.first, self.second, self.home, self.cwd):
            folder.mkdir(mode=0o700)
        self.env = dict(os.environ, PYTHONPATH=os.pathsep.join(
            [str(ROOT / 'tests/fixtures/offline'), str(ROOT)]), PYTHONUTF8='1')
        for key in ('HOME', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'XDG_CONFIG_HOME',
                    'XDG_CACHE_HOME', 'XDG_STATE_HOME', 'XDG_DATA_HOME', 'PROXY_WORKBENCH_DATA',
                    'PROXY_WORKBENCH_LOGS', 'PROXY_WORKBENCH_CACHE', 'PROXY_WORKBENCH_PREVIOUS_DATA'):
            self.env[key] = str(self.home)
        for key in ('DISPLAY', 'WAYLAND_DISPLAY', 'APPDIR', 'APPIMAGE'):
            self.env.pop(key, None)

    def launch(self, folder, *args, expected=0):
        env = self.env.copy()
        if self.linux:
            launcher = 'linux_portable.py'
            executable = self.mount / 'usr/bin/proxy-workbench'
            env.update(APPDIR=str(self.mount), APPIMAGE=str(folder / self.image))
        else:
            launcher = 'cli_launcher.py' if args else 'desktop_launcher.py'
            executable = folder / (kit.CLI_EXE if args else kit.GUI_EXE)
        result = subprocess.run([sys.executable, '-B', '-c', BOOT, ROOT / 'packaging' / launcher,
                                 executable, *args], env=env, cwd=self.cwd, capture_output=True,
                                encoding='utf-8', timeout=40)
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        for path in (self.cwd, self.home):
            self.assertEqual(list(path.iterdir()), [])
        if expected:
            self.assertEqual(result.stdout, '')
            self.assertIn('ext4' if self.linux else 'NTFS', result.stderr)
            return
        return json.loads(result.stdout)

    def transfer(self):
        relative = self.image + '.profile' if self.linux else '.'
        data = self.first / relative / 'data'
        self.assertEqual(self.launch(self.first, 'profile', 'list', '--json'), [])
        example = ROOT / 'examples/gallery/service-basic.json'
        saved = self.launch(self.first, 'profile-gallery', 'install', example, '--db', data,
                            '--confirm-sha256', sha(example.read_bytes()), '--json')['result']
        # Copy across distinct directories as on two media, then retire the source.
        shutil.copytree(self.first, self.second, dirs_exist_ok=True)
        self.first.rename(self.work / 'offline')
        base = self.second / relative
        parent = base / 'data' if self.linux else base
        layout = self.launch(self.second)
        self.assertEqual(layout['mode'], 'portable')
        self.assertEqual(Path(layout['root']), base)
        self.assertEqual(Path(layout['data']), base / 'data')
        for key in ('cache', 'logs'):
            self.assertEqual(Path(layout[key]), parent / key)
        self.assertEqual(self.launch(self.second, '--print-paths')['layout'], layout)
        row, = self.launch(self.second, 'profile', 'list', '--json')
        self.assertEqual({key: row[key] for key in saved}, saved)
        self.assertFalse(self.first.exists())

        before = snapshot(self.second)
        self.launch(self.second, '--data', data, '--print-paths', expected=2)
        self.assertFalse(self.first.exists())
        self.assertEqual(snapshot(self.second), before)
        if os.name == 'nt' or os.geteuid() != 0:
            database = base / 'data/proxies.sqlite3'
            mode = stat.S_IMODE(database.stat().st_mode)
            database.chmod(0o400)
            try:
                self.launch(self.second, 'profile', 'list', '--json', expected=2)
                self.assertEqual(snapshot(self.second), before)
            finally:
                database.chmod(mode)
        self.assertEqual(self.launch(self.second, 'profile', 'list', '--json'), [row])

    def test_windows_kit(self):
        self.linux = False
        dist = self.work / 'dist'
        dist.mkdir()
        artifacts = []
        for name, subsystem in ((kit.GUI_EXE, 2), (kit.CLI_EXE, 3)):
            content = pe(subsystem, filler=b'fixture' * 1000)
            (dist / name).write_bytes(content)
            artifacts.append(dict(name=name, bytes=len(content), sha256=sha(content)))
        manifest = dict(schema=1, product=kit.PRODUCT, version='3.1.0', built_at=1765000000,
                        artifacts=artifacts, verified=dict(launched=True),
                        subsystems={kit.GUI_EXE: 'windows-gui', kit.CLI_EXE: 'windows-console'})
        (dist / 'proxy-workbench-3.1.0-windows-x64.manifest.json').write_text(json.dumps(manifest))
        component(self, dist)
        archive = kit.build_kit(dist, out=self.work, cores=())
        kit.install_kit(archive.path, self.first, sha256=archive.sha256)
        self.transfer()

    @unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'AppImage requires an ordinary POSIX user')
    def test_appimage(self):
        self.linux = True
        self.image = 'Proxy Workbench.AppImage'
        (self.first / self.image).write_bytes(b'image placeholder')
        self.mount = self.work / 'mount'
        binary = self.mount / 'usr/bin/proxy-workbench'
        binary.parent.mkdir(parents=True)
        binary.touch()
        before = snapshot(self.mount)
        self.transfer()
        self.assertEqual(snapshot(self.mount), before)

    def test_failed_write_does_not_adopt_or_leave_a_partial_profile(self):
        for linux in (True, False):
            for adopt in (False, True):
                with self.subTest(linux=linux, adopt=adopt):
                    base = self.work / f'profile-{linux}-{adopt}'
                    base.mkdir(mode=0o700)
                    if adopt:
                        (base / 'data').mkdir(mode=0o700)
                        (base / 'data/keep').write_bytes(b'old')
                    before = snapshot(base)
                    identity = base / 'data' / desktop.PORTABLE_PROFILE_ID
                    sync = os.fsync

                    def full_on_marker(fd):
                        if identity.exists():
                            raise OSError('full')
                        sync(fd)

                    with patch.object(os, 'fsync', side_effect=full_on_marker):
                        with self.assertRaises(OSError):
                            portable_profile.prepare(base, [portable_profile.ADOPT] if adopt else [], linux=linux)
                    self.assertEqual(snapshot(base), before)
                    self.assertFalse(identity.exists())

    @unittest.skipUnless(os.name == 'posix', 'POSIX directory modes')
    def test_read_only_logs_refuse_adoption_before_any_write_probe(self):
        for linux in (True, False):
            with self.subTest(linux=linux):
                base = self.work / f'old-{linux}'
                base.mkdir(mode=0o700)
                data = base / 'data'
                data.mkdir(mode=0o700)
                (data / 'keep').write_bytes(b'old')
                logs = (data if linux else base) / 'logs'
                logs.mkdir(mode=0o500)
                before = snapshot(base)
                with patch.object(tempfile, 'NamedTemporaryFile') as probe:
                    with self.assertRaises(ValueError):
                        portable_profile.prepare(base, [portable_profile.ADOPT], linux=linux)
                    probe.assert_not_called()
                self.assertEqual(before, snapshot(base))
