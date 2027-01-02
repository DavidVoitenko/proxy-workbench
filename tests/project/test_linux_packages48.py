"""Tests for Linux .deb/.rpm/PKGBUILD packaging, installed mode, Dockerfile, and deterministic bytecode."""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'packaging'))
sys.path.insert(0, str(ROOT / 'packaging' / 'linux_packages'))
try:
    import build as pkg_build
    import build_linux_portable as portable_builder
    import linux_portable as launcher
finally:
    sys.path.pop(0)
    sys.path.pop(0)


def _make_fake_appdir(base: Path) -> Path:
    appdir = base / 'Workbench.AppDir'
    bin_dir = appdir / 'usr' / 'bin'
    bin_dir.mkdir(parents=True)
    binary = bin_dir / 'proxy-workbench'
    binary.write_bytes(b'\x7fELF\x02\x01\x01' + b'\0' * 11 + b'\x3e\x00' + b'\0' * 44)
    binary.chmod(0o755)
    core = bin_dir / 'mihomo-linux-amd64'
    core.write_bytes(b'core')
    core.chmod(0o755)
    (appdir / 'LICENSE').write_text('AGPL-3.0-only\n', encoding='utf-8')
    notices = appdir / 'usr' / 'share' / 'licenses' / 'proxy-workbench'
    notices.mkdir(parents=True)
    (notices / 'THIRD_PARTY_NOTICES.md').write_text('notices\n', encoding='utf-8')
    shutil.copyfile(ROOT / 'proxy_workbench' / 'tray' / 'app-icon.png', appdir / 'proxy-workbench.png')
    return appdir


def _read_ar(data: bytes) -> dict[str, bytes]:
    if not data.startswith(b'!<arch>\n'):
        raise AssertionError('not an ar archive')
    pos = 8
    members: dict[str, bytes] = {}
    while pos < len(data):
        header = data[pos:pos + 60]
        if len(header) != 60 or header[58:60] != b'`\n':
            raise AssertionError('invalid ar header')
        name = header[:16].decode('ascii').strip()
        size = int(header[48:58].decode('ascii').strip())
        pos += 60
        members[name] = data[pos:pos + size]
        pos += size + (size % 2)
    return members


class LinuxPackagesTests(unittest.TestCase):
    def test_deb_build_is_reproducible_and_complete(self):
        with tempfile.TemporaryDirectory() as work:
            base = Path(work)
            appdir = _make_fake_appdir(base)
            out1, out2 = base / 'out1', base / 'out2'
            r1 = pkg_build.build_deb(appdir, out1, version='4.8.0', arch='x86_64')
            time.sleep(1.1)
            r2 = pkg_build.build_deb(appdir, out2, version='4.8.0', arch='x86_64')
            self.assertEqual(r1['file'], 'proxy-workbench_4.8.0_amd64.deb')
            self.assertEqual(r1['sha256'], r2['sha256'])
            p1, p2 = out1 / r1['file'], out2 / r2['file']
            self.assertEqual(p1.read_bytes(), p2.read_bytes())
            sha_line = (out1 / (r1['file'] + '.sha256')).read_text(encoding='ascii')
            self.assertEqual(sha_line, f"{r1['sha256']}  {r1['file']}\n")

            members = _read_ar(p1.read_bytes())
            self.assertEqual(list(members), ['debian-binary', 'control.tar.gz', 'data.tar.gz'])
            self.assertEqual(members['debian-binary'], b'2.0\n')

            with tarfile.open(fileobj=io.BytesIO(members['control.tar.gz']), mode='r:gz') as ctl:
                names = set(ctl.getnames())
                self.assertTrue({'./control', './md5sums', './postinst', './prerm', './postrm'} <= names)
                control = ctl.extractfile('./control').read().decode('utf-8')
                self.assertIn('Package: proxy-workbench\n', control)
                self.assertIn('Version: 4.8.0\n', control)
                self.assertIn('Architecture: amd64\n', control)
                for script in ('./postinst', './prerm', './postrm'):
                    raw = ctl.extractfile(script).read()
                    check = subprocess.run(['sh', '-n'], input=raw, capture_output=True)
                    self.assertEqual(check.returncode, 0, check.stderr)
                prerm = ctl.extractfile('./prerm').read().decode('utf-8')
                self.assertIn('remove|purge', prerm)
                self.assertIn('--restore-system-proxy', prerm)

            with tarfile.open(fileobj=io.BytesIO(members['data.tar.gz']), mode='r:gz') as data:
                names = set(data.getnames())
                for expected in (
                    './opt/proxy-workbench/usr/bin/proxy-workbench',
                    './opt/proxy-workbench/usr/bin/mihomo-linux-amd64',
                    './opt/proxy-workbench/usr/share/proxy-workbench/installed-package',
                    './usr/bin/proxy-workbench',
                    './usr/share/applications/proxy-workbench.desktop',
                    './usr/share/icons/hicolor/256x256/apps/proxy-workbench.png',
                    './usr/share/doc/proxy-workbench/copyright',
                ):
                    self.assertIn(expected, names)
                wrapper = data.extractfile('./usr/bin/proxy-workbench').read()
                self.assertEqual(subprocess.run(['sh', '-n'], input=wrapper, capture_output=True).returncode, 0)
                desktop = data.extractfile('./usr/share/applications/proxy-workbench.desktop').read().decode('utf-8')
                self.assertIn('Exec=/usr/bin/proxy-workbench\n', desktop)
                self.assertIn('Icon=proxy-workbench\n', desktop)
                icon = data.extractfile('./usr/share/icons/hicolor/256x256/apps/proxy-workbench.png').read()
                self.assertTrue(icon.startswith(b'\x89PNG'))
                self.assertEqual(struct.unpack('>II', icon[16:24]), (256, 256))

            # ARM64 naming check
            arm = pkg_build.build_deb(appdir, out1, version='4.8.0', arch='arm64')
            self.assertEqual(arm['file'], 'proxy-workbench_4.8.0_arm64.deb')

    def test_rpm_spec_and_pkgbuild_are_valid_and_local_only(self):
        with tempfile.TemporaryDirectory() as work:
            base = Path(work)
            for arch, rpm_arch in (('x86_64', 'x86_64'), ('arm64', 'aarch64')):
                spec_path = base / f'pwb-{arch}.spec'
                pkg_build.build_rpm(base, base, version='4.8.0', arch=arch, write_spec_only=spec_path)
                spec = spec_path.read_text(encoding='utf-8')
                self.assertIn(f'BuildArch: {rpm_arch}', spec)
                self.assertIn('AutoReqProv: no', spec)
                self.assertIn('_source_date_epoch_from_changelog 0', spec)
                self.assertIn('%preun', spec)
                self.assertIn('if [ "$1" -eq 0 ]; then', spec)
                self.assertIn('--restore-system-proxy', spec)
                self.assertEqual(pkg_build.rpm_name('4.8.0', arch), f'proxy-workbench-4.8.0-1.{rpm_arch}.rpm')

        pkgbuild = ROOT / 'packaging' / 'linux_packages' / 'PKGBUILD'
        install_sh = ROOT / 'packaging' / 'linux_packages' / 'proxy-workbench.install'
        for path, shell in ((pkgbuild, 'bash'), (install_sh, 'sh')):
            if shutil.which(shell):
                res = subprocess.run([shell, '-n', str(path)], capture_output=True, text=True)
                self.assertEqual(res.returncode, 0, res.stderr)
        text = pkgbuild.read_text(encoding='utf-8')
        self.assertIn("arch=('x86_64' 'aarch64')", text)
        self.assertIn('installed-package', text)
        self.assertNotIn('aur.archlinux.org', text)
        self.assertNotIn('git push', text)
        self.assertIn('pre_remove()', install_sh.read_text(encoding='utf-8'))

    @unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'POSIX non-root')
    def test_frozen_main_installed_package_and_restore_flag(self):
        with tempfile.TemporaryDirectory() as work:
            appdir = Path(work).resolve() / 'opt' / 'proxy-workbench'
            marker = appdir / 'usr' / 'share' / 'proxy-workbench' / 'installed-package'
            marker.parent.mkdir(parents=True)
            marker.write_text('installed-package\n', encoding='utf-8')
            exe = appdir / 'usr' / 'bin' / 'proxy-workbench'
            exe.parent.mkdir(parents=True)
            exe.touch()
            with (
                patch.object(sys, 'frozen', True, create=True),
                patch.object(sys, 'executable', str(exe)),
                patch.dict(os.environ, {'APPDIR': str(appdir)}, clear=True),
                patch('proxy_workbench.network.system_proxy_runtime.restore_after_power_loss', return_value=0) as restore,
            ):
                self.assertEqual(launcher.frozen_main(['--restore-system-proxy']), 0)
                restore.assert_called_once_with()

            with (
                patch.object(sys, 'frozen', True, create=True),
                patch.object(sys, 'executable', str(exe)),
                patch.object(sys, '_MEIPASS', str(appdir), create=True),
                patch.dict(os.environ, {'APPDIR': str(appdir)}, clear=True),
                patch('proxy_workbench.desktop.updates.portable_profile.prepare') as prepare,
                patch('proxy_workbench.__main__._launches_app', return_value=False),
                patch('proxy_workbench.__main__.main', return_value=0) as app_main,
            ):
                self.assertEqual(launcher.frozen_main(['--version']), 0)
                prepare.assert_not_called()
                app_main.assert_called_once_with(['--version'])
                self.assertFalse((appdir.parent / 'proxy-workbench.profile').exists())

    def test_dockerfile_compiles_checked_hash_bytecode(self):
        text = (ROOT / 'Dockerfile').read_text(encoding='utf-8')
        self.assertIn('PYTHONDONTWRITEBYTECODE=1', text)
        self.assertIn('PYTHONHASHSEED=1', text)
        self.assertIn('compileall', text)
        self.assertIn('--invalidation-mode=checked-hash', text)

    @unittest.skipUnless(os.name == 'posix', 'POSIX permissions')
    def test_portable_compile_is_deterministic_and_checked_hash(self):
        with tempfile.TemporaryDirectory() as work:
            base = Path(work).resolve()
            first = base / 'first'
            second = base / 'second'
            r1 = portable_builder.build(first, compile_pyc=True)
            time.sleep(1.1)
            r2 = portable_builder.build(second, compile_pyc=True)
            self.assertEqual(r1['manifest_sha256'], r2['manifest_sha256'])
            pyc_files = sorted(first.rglob('*.pyc'))
            self.assertGreater(len(pyc_files), 50)
            for pyc in pyc_files:
                raw = pyc.read_bytes()
                flags = struct.unpack_from('<I', raw, 4)[0]
                self.assertEqual(flags & 0x3, 0x3, f'{pyc} is not CHECKED_HASH')
                self.assertNotIn(str(base).encode('utf-8'), raw)
                self.assertEqual(raw, (second / pyc.relative_to(first)).read_bytes())
            # verify_bundle passes on the compiled bundle
            launcher_check = subprocess.run(
                [sys.executable, '-B', str(first / 'packaging' / 'linux_portable.py'),
                 '--verify-bundle', r1['manifest_sha256']],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(launcher_check.returncode, 0, launcher_check.stderr)
            # Compiled bundle keeps PYTHONDONTWRITEBYTECODE=1 at runtime
            env = launcher.portable_environment(first)
            self.assertEqual(env.get('PYTHONDONTWRITEBYTECODE'), '1')
            self.assertNotIn('PYTHONPYCACHEPREFIX', env)

    @unittest.skipUnless(os.name == 'posix', 'POSIX permissions')
    def test_uncompiled_portable_uses_private_pycache_prefix(self):
        with tempfile.TemporaryDirectory() as work:
            base = Path(work).resolve() / 'plain'
            portable_builder.build(base, compile_pyc=False)
            with patch.dict(os.environ, {k: v for k, v in os.environ.items() if k != 'PYTHONDONTWRITEBYTECODE'}, clear=True):
                env = launcher.portable_environment(base)
            self.assertNotIn('PYTHONDONTWRITEBYTECODE', env)
            self.assertEqual(env['PYTHONPYCACHEPREFIX'], str(base / 'portable/data/cache/pycache'))

    def test_linux_scripts_parse_cleanly(self):
        for rel in (
            'packaging/linux_packages/build.py',
            'packaging/linux_packages/verify_packages.py',
            'packaging/linux_packages/verify_browsers.py',
            'packaging/linux_packages/bench_startup.py',
        ):
            res = subprocess.run([sys.executable, '-m', 'py_compile', str(ROOT / rel)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)

    @unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'POSIX non-root')
    def test_appimage_restore_flag_uses_outer_profile_journal_and_rejects_symlink(self):
        with tempfile.TemporaryDirectory() as work:
            base = Path(work).resolve()
            appdir = base / 'mounted'
            exe = appdir / 'usr' / 'bin' / 'proxy-workbench'
            exe.parent.mkdir(parents=True)
            exe.touch()
            outer = base / 'Workbench.AppImage'
            outer.touch()
            expected = base / 'Workbench.AppImage.profile' / 'data' / 'home' / '.proxy-workbench' / 'system-proxy'
            with (
                patch.object(sys, 'frozen', True, create=True),
                patch.object(sys, 'executable', str(exe)),
                patch.dict(os.environ, {'APPDIR': str(appdir), 'APPIMAGE': str(outer)}, clear=True),
                patch('proxy_workbench.network.system_proxy_runtime.restore_after_power_loss', return_value=0) as restore,
            ):
                self.assertEqual(launcher.frozen_main(['--restore-system-proxy']), 0)
                restore.assert_called_once_with(expected)

            # Symlinked outer .profile must be refused.
            target = base / 'other'
            target.mkdir(mode=0o700)
            profile = base / 'Workbench.AppImage.profile'
            profile.symlink_to(target)
            with (
                patch.object(sys, 'frozen', True, create=True),
                patch.object(sys, 'executable', str(exe)),
                patch.dict(os.environ, {'APPDIR': str(appdir), 'APPIMAGE': str(outer)}, clear=True),
                patch('proxy_workbench.network.system_proxy_runtime.restore_after_power_loss', return_value=0) as restore,
                patch('proxy_workbench.desktop.updates.portable_profile.failure', return_value=2),
            ):
                self.assertEqual(launcher.frozen_main(['--restore-system-proxy']), 2)
                restore.assert_not_called()

    def test_wrappers_and_restore_scripts_avoid_env_leak_and_su_injection(self):
        wrapper = pkg_build.WRAPPER.decode('utf-8')
        self.assertIn('unset PYTHONHOME PYTHONPATH APPIMAGE ARGV0 OWD', wrapper)
        for text in (pkg_build.RESTORE_PROXIES, (ROOT / 'packaging/linux_packages/proxy-workbench.install').read_text(encoding='utf-8')):
            self.assertNotIn('HOME=\\"$1\\"', text)
            self.assertNotIn('HOME=\\"$pwb_home\\"', text)
            self.assertNotIn('-- sh "$home"', text)
            self.assertIn('XDG_RUNTIME_DIR=/run/user/$', text)
        pkgbuild = (ROOT / 'packaging/linux_packages/PKGBUILD').read_text(encoding='utf-8')
        self.assertIn("makedepends=('squashfs-tools' 'python')", pkgbuild)
        self.assertIn('unset PYTHONHOME PYTHONPATH APPIMAGE ARGV0 OWD', pkgbuild)
        vb = (ROOT / 'packaging/linux_packages/verify_browsers.py').read_text(encoding='utf-8')
        self.assertIn('pwb-target.invalid', vb)
        self.assertIn("VIA_PROXY_OK", vb)
        self.assertIn("_run_session(desktop, target_url, port, [], crash=True)", vb)
        vp = (ROOT / 'packaging/linux_packages/verify_packages.py').read_text(encoding='utf-8')
        self.assertIn('system-proxy-recovery.json', vp)
        self.assertIn('recovery journal remained after removal', vp)
        self.assertIn("su -s /bin/sh - ", pkg_build.RESTORE_PROXIES)
        self.assertIn("su -s /bin/sh - ", (ROOT / 'packaging/linux_packages/proxy-workbench.install').read_text(encoding='utf-8'))

    @unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'POSIX non-root')
    def test_installed_mode_handles_udp_echo_stdin(self):
        with tempfile.TemporaryDirectory() as work:
            appdir = Path(work).resolve() / 'opt' / 'proxy-workbench'
            marker = appdir / 'usr' / 'share' / 'proxy-workbench' / 'installed-package'
            marker.parent.mkdir(parents=True)
            marker.write_text('installed-package\n', encoding='utf-8')
            exe = appdir / 'usr' / 'bin' / 'proxy-workbench'
            exe.parent.mkdir(parents=True)
            exe.touch()
            with (
                patch.object(sys, 'frozen', True, create=True),
                patch.object(sys, 'executable', str(exe)),
                patch.object(sys, '_MEIPASS', str(appdir), create=True),
                patch.dict(os.environ, {'APPDIR': str(appdir)}, clear=True),
                patch('proxy_workbench.vpn.udp.configure_private_pipe') as cfg_pipe,
                patch('proxy_workbench.__main__._launches_app', return_value=False),
                patch('proxy_workbench.__main__.main', return_value=0) as app_main,
            ):
                self.assertEqual(launcher.frozen_main(['--udp-echo-stdin', 'gui']), 0)
                cfg_pipe.assert_called_once_with(sys.stdin)
                app_main.assert_called_once_with(['gui'])

    @unittest.skipUnless(os.name == 'posix' and os.geteuid() != 0, 'POSIX non-root')
    def test_gnome_appimage_restore_sets_portable_home_and_preserves_login(self):
        from proxy_workbench.desktop.updates import portable_profile
        with tempfile.TemporaryDirectory() as work:
            base = Path(work).resolve()
            appdir = base / 'mounted'
            exe = appdir / 'usr' / 'bin' / 'proxy-workbench'
            exe.parent.mkdir(parents=True)
            exe.touch()
            outer = base / 'Workbench.AppImage'
            outer.touch()
            login_home = str(base / 'login-home')
            seen = {}

            def fake_restore(journal_dir):
                seen['journal_dir'] = journal_dir
                seen['home'] = os.environ.get('HOME')
                seen['xdg'] = os.environ.get('XDG_CONFIG_HOME')
                seen['login'] = dict(portable_profile.login)
                return 0

            with (
                patch.object(launcher, 'GNOME_FLAVOR', True),
                patch.object(launcher, '_gnome_config', return_value=None),
                patch.object(sys, 'frozen', True, create=True),
                patch.object(sys, 'executable', str(exe)),
                patch.dict(os.environ, {'APPDIR': str(appdir), 'APPIMAGE': str(outer), 'HOME': login_home}, clear=True),
                patch('proxy_workbench.network.system_proxy_runtime.restore_after_power_loss', side_effect=fake_restore),
            ):
                self.assertEqual(launcher.frozen_main(['--restore-system-proxy']), 0)
                self.assertEqual(os.environ.get('HOME'), login_home)
                self.assertNotIn('XDG_CONFIG_HOME', os.environ)
                self.assertNotIn('GSETTINGS_BACKEND', os.environ)
            profile = base / 'Workbench.AppImage.profile'
            self.assertEqual(seen['journal_dir'], profile / 'data/home/.proxy-workbench/system-proxy')
            self.assertEqual(seen['home'], str(profile / 'data/home'))
            self.assertEqual(seen['xdg'], str(profile / 'data/home/.config'))
            self.assertEqual(seen['login']['HOME'], login_home)

    def test_deb_falls_back_to_repo_license_and_unpack_validates_header(self):
        with tempfile.TemporaryDirectory() as work:
            base = Path(work)
            appdir = _make_fake_appdir(base)
            (appdir / 'LICENSE').unlink()
            receipt = pkg_build.build_deb(appdir, base / 'out', version='4.8.0', arch='x86_64')
            members = _read_ar((base / 'out' / receipt['file']).read_bytes())
            with tarfile.open(fileobj=io.BytesIO(members['data.tar.gz']), mode='r:gz') as data:
                self.assertIn('./usr/share/doc/proxy-workbench/copyright', data.getnames())
            bad_img = base / 'bad.AppImage'
            bad_img.write_bytes(b'not-an-elf')
            with patch.object(pkg_build.shutil, 'which', return_value='/usr/bin/unsquashfs'):
                with self.assertRaisesRegex(ValueError, 'not a type-2 AppImage'):
                    pkg_build._unpack_appimage(bad_img, base / 'dest')

    def test_verify_packages_checks_pkg_manager_version_and_binary_prefix(self):
        import verify_packages as vp
        with tempfile.TemporaryDirectory() as work:
            home = Path(work)
            def fake_run(*cmd, check=True):
                if cmd[0] == 'dpkg-query':
                    return subprocess.CompletedProcess(cmd, 0, stdout='4.6.9\n', stderr='')
                if cmd[0] == 'runuser':
                    return subprocess.CompletedProcess(cmd, 0, stdout='Proxy Workbench 4.7.0\n', stderr='')
                raise AssertionError(cmd)
            with (
                patch.object(vp, 'INSTALLED_PATHS', (home,)),
                patch.object(vp, '_run', side_effect=fake_run),
                patch.object(vp.Path, 'read_text', return_value='Exec=/usr/bin/proxy-workbench\nIcon=proxy-workbench\n'),
            ):
                vp._verify_installed('deb', '4.6.9', 'pwbtest', home)
                with self.assertRaisesRegex(RuntimeError, 'expected installed package version 4.8.0'):
                    vp._verify_installed('deb', '4.8.0', 'pwbtest', home)

    def test_verify_browsers_and_workflow_fixes(self):
        vb = (ROOT / 'packaging/linux_packages/verify_browsers.py').read_text(encoding='utf-8')
        self.assertIn('sys.path.insert(0, str(ROOT))', vb)
        self.assertIn('--screenshot', vb)
        self.assertIn('KDE_SESSION_VERSION', vb)
        self.assertIn('_check_proxy_bypassed', vb)
        wf = (ROOT / '.github/workflows/linux-first-start.yml').read_text(encoding='utf-8')
        self.assertIn('--version 4.6.9', wf)
        self.assertIn('out1/VERSION', wf)
        self.assertIn('ENV PYTHONPATH=/app', wf)
        self.assertIn('libkf5config-bin', wf)
        self.assertIn('--before-docker-image', wf)


if __name__ == '__main__':
    unittest.main()
