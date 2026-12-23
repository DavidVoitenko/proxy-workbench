"""Opt-in native Homebrew file loader checks. No tap or package is installed."""
import os
from pathlib import Path
import sys
import unittest

from tests.project.test_package_managers import VERSION, pm
import package_managers_native as native


@unittest.skipUnless(sys.platform == 'darwin' and os.environ.get('PWB_TEST_BREW') == '1',
                     'requires an explicit macOS Homebrew run')
class BrewCaskTests(unittest.TestCase):
    def setUp(self):
        images = {
            arch: dict(name=f'proxy-workbench-{VERSION}-macos-{arch}.dmg',
                       sha256=native.catalog.sha(arch.encode()))
            for arch in pm.MAC_ARCHES
        }
        project = pm.project_facts()
        self.cask = pm.render_homebrew(VERSION, images, project)['homebrew/proxy-workbench.rb']
        self.win = dict(version=VERSION, targets=dict(winget=dict(description=project['description'])))
        self.tap = dict(targets=dict(homebrew=dict(artifacts=images)))

    def test_native_validation_resolves_both_architectures(self):
        receipt = native.homebrew(self.win, self.tap, {native.CASK: native.catalog.sha(self.cask.encode())})
        self.assertEqual(receipt['status'], 'passed')
        self.assertEqual(receipt['architectures'], ['arm64', 'x86_64'])

    def test_wrong_token_or_app_layout_is_rejected_by_homebrew_loader(self):
        # Feed only these fixed test cases to the trusted Ruby helper. The normal
        # validator would reject a changed catalog before invoking Homebrew.
        app = 'app "Proxy Workbench.app"'
        cases = [
            self.cask.replace('cask "proxy-workbench"', 'cask "wrong-token"'),
            self.cask.replace(app, 'app "Nested/Proxy Workbench.app"'),
            self.cask.replace(app, app + ', target: "Renamed.app"'),
            self.cask.replace(app, app + '\n  binary "extra"'),
        ]
        for source in cases:
            with self.subTest(source=source), self.assertRaisesRegex(pm.PackageManagerError, 'brew validation failed'):
                native.run_tool('brew', 'ruby', str(Path(native.__file__).with_suffix('.rb').resolve()),
                                data=source.encode())
