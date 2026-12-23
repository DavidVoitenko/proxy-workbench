"""Offline SDK payload and install recipe tests. No package manager, device or listener."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

from proxy_workbench import __version__
from tests.support.offline_guard import offline_network


ROOT = Path(__file__).resolve().parents[2]
PACKAGE = ROOT / 'packaging' / 'openwrt'


@unittest.skipUnless(os.name == 'posix' and shutil.which('make'), 'requires make on a POSIX build host')
class OpenWrtPackage(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.home / 'proxy-workbench'
        self.rootfs = self.home / 'installed'
        self.env = dict(os.environ, HOME=str(self.home), PROXY_WORKBENCH_DATA=str(self.home / 'data'),
                        PROXY_WORKBENCH_LANG='en')
        self.env.pop('TOPDIR', None)

    def invoke(self, *args, cwd=None, ok=True):
        run = subprocess.run(args, cwd=cwd or self.home, env=self.env, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, timeout=75, check=False)
        self.assertEqual(run.returncode == 0, ok, run.stdout[-1200:])
        return run.stdout

    def make(self, target, *, ok=True):
        return self.invoke('make', '-C', PACKAGE, target, 'PYTHON=' + sys.executable,
                           'OUT=' + str(self.source), ok=ok)

    def install_tree(self):
        # Exercise the actual SDK recipe's commands using local copy macros.
        # This checks paths and modes, not the SDK's binary package writer.
        rules = self.home / 'rules.mk'
        rules.write_text('INCLUDE_DIR:=$(TOPDIR)\nPKG_BUILD_DIR:=$(TOPDIR)/build\nCP:=cp -fpR\n'
                         'INSTALL_DIR:=mkdir -p\nINSTALL_BIN:=install -m 0755\n')
        (self.home / 'package.mk').write_text('')
        steps = self.home / 'steps.mk'
        steps.write_text('install-tree:\n\t$(Build/Prepare)\n'
                         '\t$(call Package/proxy-workbench/install,$(TOPDIR)/installed)\n')
        self.invoke('make', '-f', 'Makefile', '-f', steps, 'TOPDIR=' + str(self.home),
                    'install-tree', cwd=self.source)

    def test_isolated_wheel_stage_and_manual_cli(self):
        self.make('stage')
        self.make('verify')
        self.assertEqual((self.source / 'stop_for_upgrade.py').read_bytes(),
                         (PACKAGE / 'stop_for_upgrade.py').read_bytes())
        self.install_tree()
        lib = self.rootfs / 'usr/lib/proxy-workbench'
        entry = self.rootfs / 'usr/bin/proxy-workbench'
        self.assertTrue(os.access(entry, os.X_OK))
        self.assertEqual({p.name for p in self.rootfs.iterdir()}, {'usr'})
        self.assertEqual({p.name for p in (self.rootfs / 'usr/bin').iterdir()}, {'proxy-workbench'})
        self.assertFalse(any(p.suffix in ('.so', '.pyc', '.pyd', '.dylib', '.exe', '.pth')
                             for p in self.rootfs.rglob('*')))
        self.assertTrue((lib / 'proxy_workbench/data/service_sets.json').is_file())
        self.assertTrue((lib / 'proxy_workbench/gallery/demo-public-api.json').is_file())
        self.assertTrue((lib / 'proxy_workbench/ui/index.html').is_file())
        for folder in ('', 'data', 'unblock'):
            self.assertEqual({path.name for path in (lib / 'proxy_workbench' / folder).iterdir() if path.is_file()},
                             {path.name for path in (ROOT / 'proxy_workbench' / folder).iterdir()
                              if path.suffix in ('.py', '.json')})
        runtime = json.loads((lib / 'runtime.json').read_text())
        self.assertEqual(runtime['version'], __version__)
        requirements = tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']['dependencies']
        self.assertIn('cryptography==' + runtime['cryptography'], requirements)
        self.assertIn('httpx[socks]==' + runtime['packages']['httpx'], requirements)
        for package in ('httpx', 'socksio', 'certifi', 'tzdata', 'httpcore', 'anyio', 'h11'):
            self.assertTrue((lib / package / '__init__.py').is_file())
        self.assertFalse((lib / 'cryptography').exists())
        self.assertFalse((lib / 'keyring').exists())
        # Use the build host's interpreter for the staged script, from an
        # empty working directory. Never run opkg, apk or any SDK action.
        cli = (sys.executable, '-B', entry)
        self.assertIn(__version__, self.invoke(*cli, '--version'))
        self.assertIn('--help', self.invoke(*cli))
        self.assertIn('CLI-only', self.invoke(*cli, 'gui', ok=False))
        self.assertFalse((self.home / 'data').exists())
        report = json.loads(self.invoke(*cli, 'geo', 'status', '--json'))
        self.assertEqual(Path(report['data']).resolve(), (self.home / 'data').resolve())
        self.assertTrue((self.home / 'data/workbench.lock').exists())
        other = self.home / 'other'
        alternate = json.loads(self.invoke(*cli, 'geo', 'status', '--data', other, '--json'))
        self.assertEqual(Path(alternate['data']).resolve(), other.resolve())
        runtime['cryptography'] = 'mismatched'
        (lib / 'runtime.json').write_text(json.dumps(runtime))
        self.assertIn('requires python3-cryptography', self.invoke(*cli, '--version', ok=False))
        self.make('verify')
        (self.source / 'files/unexpected.db').write_bytes(b'synthetic test')
        self.make('verify', ok=False)

    def test_unsupported_target_and_existing_destination(self):
        self.invoke('make', '-C', PACKAGE, 'stage', 'PYTHON=' + sys.executable, 'OUT=' + str(self.source),
                    'TARGET_PYTHON=3.10', ok=False)
        self.assertFalse(self.source.exists())
        self.source.mkdir()
        (self.source / 'sentinel').write_text('kept')
        self.make('stage', ok=False)
        self.assertEqual([p.name for p in self.source.iterdir()], ['sentinel'])
