"""Offline Installer tests. No keychain, Apple services or installation."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import plistlib
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'packaging'))
import build_macos_pkg as pkg


class MacPackageTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.app = self.home / pkg.BUNDLE
        self.launcher = pkg.mac.bundle_executable(self.app)
        self.launcher.parent.mkdir(parents=True)
        self.launcher.write_bytes(b'fake')
        self.launcher.chmod(0o755)
        self.plist = self.app / 'Contents' / 'Info.plist'
        self.info = dict(CFBundleIdentifier='org.proxyworkbench.app', CFBundleExecutable='Proxy Workbench',
                         CFBundlePackageType='APPL', CFBundleVersion=pkg.PRODUCT_VERSION,
                         CFBundleShortVersionString=pkg.PRODUCT_VERSION, LSMinimumSystemVersion=pkg.MIN_OS)
        self.plist.write_bytes(plistlib.dumps(self.info))
        self.dist = self.home / 'output'
        self.args = ['--app', str(self.app), '--dist', str(self.dist), '--arch', 'arm64']
        self.run = self.enterContext(patch.object(pkg.subprocess, 'run', side_effect=AssertionError))
        self.stdout = self.enterContext(redirect_stdout(io.StringIO()))
        self.stderr = self.enterContext(redirect_stderr(io.StringIO()))

    def test_release_refused_before_tools_or_output(self):
        self.assertEqual(pkg.main(self.args), 3)
        self.assertIn('Developer ID Installer', self.stderr.getvalue())
        with self.assertRaises(SystemExit):
            pkg.main(self.args + ['--test-unsigned', '--sign'])
        self.run.assert_not_called()
        self.assertFalse(self.dist.exists())

    def test_bundle_metadata_must_match_project(self):
        for key in self.info:
            with self.subTest(key=key), self.assertRaisesRegex(pkg.BuildError, key):
                self.plist.write_bytes(plistlib.dumps({**self.info, key: 'other'}))
                # Supply the inventory separately on Windows, where NTFS
                # does not expose the POSIX bundle modes under test on Mac.
                entries = pkg.inventory(self.app) if sys.platform != 'win32' else {}
                pkg.verify_app(self.app, 'arm64', entries)
        self.plist.write_bytes(b'<broken')
        with patch.object(pkg.sys, 'platform', 'darwin'):
            self.assertEqual(pkg.main(self.args + ['--test-unsigned']), 2)
        self.run.assert_not_called()

    @unittest.skipIf(sys.platform == 'win32', 'POSIX bundle symlinks and modes')
    def test_no_external_links_or_unsafe_files(self):
        link = self.app / 'link'
        link.symlink_to('Contents/Info.plist')
        self.assertEqual(pkg.inventory(self.app)[pkg.BUNDLE + '/link'][1], 'Contents/Info.plist')
        link.unlink()
        (self.home / 'outside').touch()
        link.symlink_to('../outside')
        with self.assertRaisesRegex(pkg.BuildError, 'Unsafe link'):
            pkg.inventory(self.app)
        link.unlink()
        self.launcher.chmod(0o4755)
        with self.assertRaisesRegex(pkg.BuildError, 'Unsafe permissions'):
            pkg.inventory(self.app)

    @unittest.skipIf(sys.platform == 'win32', 'POSIX execute bits')
    def test_wrong_helper_architecture_or_universal_slice(self):
        helper = self.launcher.parent / 'helper'
        helper.write_bytes(b'fake')
        helper.chmod(0o755)
        for arches in ('x86_64', 'arm64 x86_64'):
            def inspect(command, flag, path):
                self.assertEqual((command, flag), ('/usr/bin/lipo', '-archs'))
                return arches if path == helper else 'arm64'
            with patch.object(pkg.mac, 'verify_bundle'), patch.object(pkg, 'tool', inspect), \
                    self.assertRaisesRegex(pkg.BuildError, 'helper'):
                pkg.verify_app(self.app, 'arm64', pkg.inventory(self.app))

    def metadata(self):
        identity, version = pkg.IDENTIFIER, pkg.PRODUCT_VERSION
        bundle = f'id="{identity}" CFBundleVersion="{version}" CFBundleShortVersionString="{version}"'
        distribution = ET.fromstring(f"""
            <installer-gui-script>
              <options require-scripts="false" hostArchitectures="arm64"/>
              <volume-check><allowed-os-versions><os-version min="{pkg.MIN_OS}"/></allowed-os-versions></volume-check>
              <pkg-ref id="{identity}"><bundle-version><bundle {bundle} path="{pkg.BUNDLE}"/></bundle-version></pkg-ref>
              <pkg-ref id="{identity}" version="{version}">#application.pkg</pkg-ref>
            </installer-gui-script>""")
        package = ET.fromstring(f"""
            <pkg-info identifier="{identity}" version="{version}" install-location="/Applications"
                      relocatable="false" postinstall-action="none">
              <bundle {bundle} path="./{pkg.BUNDLE}"/>
              <upgrade-bundle><bundle id="{identity}"/></upgrade-bundle>
              <strict-identifier><bundle id="{identity}"/></strict-identifier>
              <bundle-version><bundle id="{identity}"/></bundle-version>
            </pkg-info>""")
        return distribution, package

    def test_wrong_target_upgrade_policy_scripts_or_external_reference(self):
        for change in (lambda d, p: p.set('install-location', '/tmp'),
                       lambda d, p: p.set('relocatable', 'true'),
                       lambda d, p: p.set('version', 'old'),
                       lambda d, p: p.find('strict-identifier').clear(),
                       lambda d, p: p.find('upgrade-bundle').clear(),
                       lambda d, p: p.find('bundle').set('path', './Other.app'),
                       lambda d, p: ET.SubElement(p, 'scripts'),
                       lambda d, p: ET.SubElement(d, 'script'),
                       lambda d, p: d.find('options').set('hostArchitectures', 'x86_64'),
                       lambda d, p: setattr(d.findall('pkg-ref')[-1], 'text', 'file:///other.pkg')):
            distribution, package = self.metadata()
            change(distribution, package)
            with self.subTest(change=change), self.assertRaises(pkg.BuildError):
                pkg.verify_metadata(distribution, package, 'arm64')

    def fake_tool(self, command, *args):
        if command == '/usr/bin/lipo':
            return 'arm64'
        if command == '/usr/bin/ditto':
            shutil.copytree(*args)
        elif command == '/usr/bin/pkgbuild':
            component, = plistlib.loads(args[args.index('--component-plist') + 1].read_bytes())
            self.assertEqual(component['BundleOverwriteAction'], 'upgrade')
            self.assertFalse(component['BundleIsRelocatable'])
            self.assertTrue(component['BundleHasStrictIdentifier'])
            self.assertTrue(component['BundleIsVersionChecked'])
            self.assertNotIn('--scripts', args)
        elif command == '/usr/bin/productbuild':
            self.assertNotIn('--sign', args)
            if args[0] == '--distribution':
                args[-1].write_bytes(b'product')
        elif command == '/usr/sbin/pkgutil':
            self.assertEqual(args[0], '--expand-full')
            folder = args[-1] / pkg.COMPONENT
            folder.mkdir(parents=True)
            distribution, package = self.metadata()
            ET.ElementTree(distribution).write(args[-1] / 'Distribution')
            ET.ElementTree(package).write(folder / 'PackageInfo')
            (folder / 'Bom').touch()
            shutil.copytree(self.app, folder / 'Payload' / pkg.BUNDLE)
            self.modify(folder)
        elif command == '/usr/bin/lsbom':
            return '\n'.join(['.\t40755\t0\t0'] + [
                f'./{name}\t{mode:o}\t0\t0' for name, (mode, _) in pkg.inventory(self.app).items()])
        else:
            self.fail(command)

    @unittest.skipIf(sys.platform == 'win32', 'POSIX execute bits')
    def test_only_verified_product_reaches_output(self):
        with patch.object(pkg.sys, 'platform', 'darwin'), patch.object(pkg.mac, 'verify_bundle'), \
                patch.object(pkg, 'tool', self.fake_tool):
            for self.modify in (lambda c: (c / 'Scripts').touch(),
                                lambda c: (c / 'Payload' / 'extra').touch(),
                                lambda c: pkg.mac.bundle_executable(c / 'Payload' / pkg.BUNDLE).write_bytes(b'evil')):
                self.assertEqual(pkg.main(self.args + ['--test-unsigned']), 2)
                self.assertFalse(list(self.dist.iterdir()))
            self.modify = lambda c: None
            self.assertEqual(pkg.main(self.args + ['--test-unsigned']), 0, self.stderr.getvalue())
            existing, = self.dist.glob('*.pkg')
            original = existing.stat()
            self.assertEqual(pkg.main(self.args + ['--test-unsigned']), 2)
            self.assertEqual(existing.stat().st_ino, original.st_ino)
        report = json.loads(self.stdout.getvalue())
        target = Path(report['path'])
        self.assertTrue(target.name.endswith('-arm64-unsigned-test.pkg'))
        self.assertEqual(report['sha256'], pkg.digest(target))
        self.assertTrue(report['structure_verified'])
        for key in ('signed', 'notarized', 'release_ready'):
            self.assertFalse(report[key])
