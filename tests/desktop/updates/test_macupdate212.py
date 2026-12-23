"""Desktop route, encrypted recovery and real local directory exchange on synthetic apps."""
import os
from pathlib import Path
import plistlib
import shutil
from subprocess import CompletedProcess
import sys
import unittest
from unittest.mock import patch

from proxy_workbench.desktop.updates import desktop_bundle as bundle, desktop_macos as mac
from tests.desktop import test_macos_install177 as apple
from tests.delivery.test_sign_update import VERSION


@unittest.skipUnless(sys.platform == 'darwin' and os.getuid() != 0, 'unprivileged Darwin directory exchange')
class MacUpdate(unittest.TestCase):
    def setUp(self):
        c = self.case = apple.MacHandoff()
        self.addCleanup(lambda: self.assertTrue(c.doCleanups()))
        c.setUp()
        applications = c.root / 'Applications'
        self.volume = c.root / 'Volumes' / 'Proxy Workbench 2'
        self.app = applications / 'Proxy Workbench.app'
        self.source = self.volume / self.app.name
        for path, version in ((self.app, mac.PRODUCT_VERSION), (self.source, VERSION)):
            self.binary(path).parent.mkdir(parents=True)
            self.binary(path).write_text(version)
            (path / 'Contents/Info.plist').write_text(version)
        self.enterContext(patch.object(bundle, '_applications', return_value=applications))
        self.enterContext(patch.object(bundle, '_VOLUMES', self.volume.parent))
        self.readonly = self.enterContext(patch.object(bundle, '_readonly', return_value=True))
        c.host.macos_bundle.return_value = self.app
        mac.sys.executable = str(self.binary(self.app))
        self.foreign = self.fail_installed = self.fail_copy = self.foreign_team = False
        probe = c.run.side_effect

        def native(argv, **kwargs):
            result = probe(argv, **kwargs)
            if argv[0] == '/usr/bin/hdiutil':
                self.assertTrue(c.protected)
                image = c.opened()[0][-1]
                row = {'image-path': image + ('.other' if self.foreign else ''),
                       'system-entities': [{'mount-point': str(self.volume)}]}
                return CompletedProcess(argv, 0, plistlib.dumps({'images': [row]}), b'')
            if argv[0] == '/usr/bin/ditto':
                self.assertEqual(argv[1], str(self.source))
                self.assertEqual(Path(argv[2]).parent.parent, applications)
                if self.fail_copy:
                    return CompletedProcess(argv, 1, b'', b'')
                shutil.copytree(*argv[1:])
            if argv[0] == mac._CODESIGN and '--deep' in argv and argv[-1].endswith('.app'):
                path = Path(argv[-1])
                requirement = argv[-2]
                version = self.binary(path).read_text()
                if (f'info[CFBundleVersion] = "{version}"' not in requirement
                        or 'certificate leaf[subject.OU] = "ABC123DE45"' not in requirement
                        or 'identifier "org.proxyworkbench.app"' not in requirement
                        or (self.foreign_team and path == self.source)
                        or (self.fail_installed and path == self.app and version == VERSION)):
                    return CompletedProcess(argv, 1, b'', b'')
            return result
        c.run.side_effect = native
        self.finish = c.shutdown()
        self.data = (c.home / 'gui-settings.json').read_bytes()

    @staticmethod
    def binary(app):
        return app / 'Contents/MacOS/Proxy Workbench'

    def backup(self):
        folder, = self.app.parent.glob('Proxy Workbench * - *')
        return folder / self.app.name

    def assert_preserved(self):
        self.assertEqual(self.binary(self.app).read_text(), mac.PRODUCT_VERSION)
        self.assertEqual(len(self.case.opened()), 1)
        self.assertTrue(self.case.point().exists())

    def test_confirmed_install_and_start(self):
        c = self.case
        before = self.app.stat()
        self.assertEqual(self.finish(), 0, c.prompt.call_args_list)
        self.assertEqual(self.binary(self.app).read_text(), VERSION)
        self.assertTrue(os.path.samestat(self.backup().stat(), before))
        self.assertEqual(self.binary(self.backup()).read_text(), mac.PRODUCT_VERSION)
        self.assertTrue(c.point().exists())
        self.assertEqual((c.home / 'gui-settings.json').read_bytes(), self.data)
        self.assertEqual(c.prompt.call_count, 3)
        prompt = c.prompt.call_args_list[1]
        self.assertTrue(prompt.kwargs['confirm'])
        for value in (str(self.app), str(self.backup()), 'ABC123DE45', VERSION, mac.PRODUCT_VERSION):
            self.assertIn(value, prompt.args[0])
        self.assertEqual(c.opened()[1], ['/usr/bin/open', '-n', str(self.app), '--args', '--data', str(c.home)])
        self.assertEqual(self.finish(), 1)

    def test_cancel_at_replace(self):
        self.case.prompt.side_effect = [True, False]
        self.assertEqual(self.finish(), 0)
        self.assert_preserved()
        self.assertEqual(list(self.app.parent.iterdir()), [self.app])

    def test_cancel_at_start(self):
        self.case.prompt.side_effect = [True, True, False]
        self.assertEqual(self.finish(), 0)
        self.assertEqual(self.binary(self.app).read_text(), VERSION)
        self.assertEqual(self.binary(self.backup()).read_text(), mac.PRODUCT_VERSION)
        self.assertEqual(len(self.case.opened()), 1)

    def test_mount_is_not_the_approved_image(self):
        self.foreign = True
        self.assertEqual(self.finish(), 1)
        self.assert_preserved()

    def test_writable_volume(self):
        self.readonly.return_value = False
        self.assertEqual(self.finish(), 1)
        self.assert_preserved()

    def test_wrong_team(self):
        self.foreign_team = True
        self.assertEqual(self.finish(), 1)
        self.assert_preserved()
        self.assertIn('macos_app_signature_failed', self.case.prompt.call_args.args[0])

    def test_wrong_version(self):
        self.binary(self.source).write_text('0.1.0')
        self.assertEqual(self.finish(), 1)
        self.assert_preserved()

    def test_foreign_bundle_via_link(self):
        other = self.source.rename(self.volume / 'other')
        self.source.symlink_to(other)
        self.assertEqual(self.finish(), 1)
        self.assert_preserved()

    def test_fail_copy(self):
        self.fail_copy = True
        self.assertEqual(self.finish(), 1)
        self.assert_preserved()

    def test_recheck_after_consent(self):
        def confirm(text, *, confirm=False, action=None):
            if action:
                self.case.point().write_bytes(b'changed')
            return True

        self.case.prompt.side_effect = confirm
        self.assertEqual(self.finish(), 1)
        self.assert_preserved()

    def test_changed_workspace_during_start_prompt(self):
        def confirm(text, *, confirm=False, action=None):
            if confirm and self.case.prompt.call_count == 3:
                (self.case.home / 'gui-settings.json').write_text('{}')
            return True

        self.case.prompt.side_effect = confirm
        self.assertEqual(self.finish(), 1)
        self.assertEqual(self.binary(self.app).read_text(), VERSION)
        self.assertEqual(self.binary(self.backup()).read_text(), mac.PRODUCT_VERSION)
        self.assertEqual(len(self.case.opened()), 1)

    def test_failed_installed_verification_swaps_back(self):
        self.fail_installed = True
        original = self.app.stat()
        self.assertEqual(self.finish(), 1)
        self.assert_preserved()
        self.assertTrue(os.path.samestat(original, self.app.stat()))
        self.assertIn('macos_update_reverted', self.case.prompt.call_args.args[0])
