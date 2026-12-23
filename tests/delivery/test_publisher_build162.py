"""Build-time separation of asset and Desktop publishers, with no external signer."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from proxy_workbench.delivery.catalog import releases as asset_catalog
from proxy_workbench.delivery import update_preflight
from tests.project.test_package_files import package_files

ROOT = Path(__file__).resolve().parents[2]
BUILDER = runpy.run_path(str(ROOT / 'packaging/build_asset_wheel.py'))


def public():
    return Ed25519PrivateKey.generate().public_key().public_bytes_raw()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class BuildPins(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.target = self.home / 'frozen'
        self.assets = public()
        self.desktop = public()

    def cli(self, *args, exit_code=0):
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(asset_catalog.main(['publishers', *args]), exit_code)
        self.assertNotIn(self.assets.hex(), out.getvalue())
        self.assertNotIn(self.desktop.hex(), out.getvalue())
        return json.loads(out.getvalue())

    def test_require_the_installed_keys_and_do_not_accept_overrides(self):
        with patch.object(asset_catalog, '_BUILTIN_PUBLISHER', None), \
                patch.object(update_preflight, '_BUILTIN_PUBLISHER', None):
            self.assertEqual(self.cli(), dict(ok=True, publishers=dict(assets=None, desktop=None)))
            self.assertEqual(self.cli('--expect-assets', digest(self.assets), exit_code=1)['code'],
                             'publisher_not_embedded')
        with patch.object(asset_catalog, '_BUILTIN_PUBLISHER', self.assets), \
                patch.object(update_preflight, '_BUILTIN_PUBLISHER', self.desktop):
            args = '--expect-assets', digest(self.assets), '--expect-desktop', digest(self.desktop)
            self.assertEqual(self.cli(*args)['publishers'],
                             dict(assets=digest(self.assets), desktop=digest(self.desktop)))
            for key, wrong in (('--expect-assets', self.desktop), ('--expect-desktop', self.assets)):
                self.assertEqual(self.cli(key, digest(wrong), exit_code=1)['code'], 'publisher_changed')
                self.assertEqual(self.cli(key, wrong.hex()[:-1], exit_code=1)['code'], 'invalid_digest')
                self.assertEqual(self.cli(*args, key, digest(wrong), exit_code=1)['code'], 'invalid_digest')
            with patch.object(update_preflight, '_BUILTIN_PUBLISHER', self.assets):
                self.assertEqual(self.cli(exit_code=1)['code'], 'publisher_reuse')
            with patch.object(update_preflight, '_BUILTIN_PUBLISHER', b'bad'):
                self.assertEqual(self.cli(exit_code=1)['code'], 'invalid_public_key')

    def test_refuse_existing_paths_and_invalid_pairs_before_accessing_git(self):
        stage = BUILDER['stage_desktop']
        with patch.object(subprocess, 'run', side_effect=AssertionError):
            for bad in (None, self.assets, self.desktop[:-1]):
                with self.assertRaises(ValueError):
                    stage(self.target, self.assets, bad)
            with self.assertRaises(ValueError):
                stage(ROOT / 'new-private-build', self.assets, self.desktop)
            self.target.mkdir()
            with self.assertRaises(FileExistsError):
                stage(self.target, self.assets, self.desktop)
            self.assertEqual(list(self.target.iterdir()), [])
            if os.name == 'posix':
                dangling = self.home / 'existing'
                dangling.symlink_to(self.home / 'missing')
                with self.assertRaises(FileExistsError):
                    stage(dangling, self.assets, self.desktop)
                self.assertTrue(dangling.is_symlink())

    def archive(self, *, extra_link=None, omit=None):
        from proxy_workbench.delivery.portable_verify import STATIC

        paths = {p for p in STATIC if not p.startswith('packaging/')} | BUILDER['DESKTOP_FILES']
        # Use the same Git archive shape for source tarballs, wheels and Git checkouts.
        data = io.BytesIO()
        with tarfile.open(fileobj=data, mode='w:') as tar:
            for name in sorted(paths - {omit}):
                tar.add(ROOT / name, arcname=name, recursive=False)
            if extra_link:
                record = tarfile.TarInfo(extra_link)
                record.type = tarfile.SYMTYPE
                record.linkname = 'elsewhere'
                tar.addfile(record)
            for name in ('proxy_workbench/private.env', 'docs/demo.secret', 'proxy_workbench/ui/../../other.py'):
                tar.addfile(tarfile.TarInfo(name))
        return data.getvalue()

    def stage(self, **kw):
        raw = self.archive(**kw)
        rev = b'6' * 40
        with patch.object(subprocess, 'run', side_effect=[
                subprocess.CompletedProcess([], 0, stdout=rev + b'\n'),
                subprocess.CompletedProcess([], 0, stdout=raw)]) as git:
            self.assertEqual(BUILDER['stage_desktop'](self.target, self.assets, self.desktop), rev.decode())
            self.assertIn(rev.decode(), git.call_args.args[0])
            self.assertEqual(git.call_args.kwargs['env']['GIT_NO_LAZY_FETCH'], '1')

    @unittest.skipUnless(os.name == 'nt' or sys.platform.startswith(('darwin', 'linux')), 'exclusive rename')
    def test_private_stage_has_separate_publishers_and_only_runtime_resources(self):
        self.stage()
        for module, public_key, other in [('MODULE', self.assets, self.desktop),
                                           ('DESKTOP_MODULE', self.desktop, self.assets)]:
            data = (self.target / BUILDER[module]).read_bytes()
            self.assertIn(public_key.hex().encode(), data)
            self.assertNotIn(other.hex().encode(), data)
            self.assertNotIn(BUILDER['MARKER'], data)
            self.assertIn(BUILDER['MARKER'], (ROOT / BUILDER[module]).read_bytes())
        # The staged folder builds alone, so it needs every script that another one imports.
        staged = {path.stem for path in (self.target / 'packaging').glob('*.py')}
        for script in (item for item in (self.target / 'packaging').iterdir() if item.is_file()):     # Not the icon.
            code = script.read_text(encoding='utf-8')
            used = {*re.findall(r'^ *(?:import|from) (\w+)', code, re.M), *re.findall(r"'packaging' / '(\w+)\.py'", code)}
            self.assertEqual({name for name in used - staged if (ROOT / f'packaging/{name}.py').is_file()}, set(), script.name)
        self.assertFalse((self.target / 'proxy_workbench/private.env').exists())
        self.assertFalse((self.target / 'docs/demo.secret').exists())
        self.assertFalse((self.target / 'other.py').exists())
        self.assertEqual(list(self.home.iterdir()), [self.target])
        if os.name == 'posix':
            self.assertEqual(self.target.stat().st_mode & 0o077, 0)

    def test_every_module_and_data_file_reaches_the_desktop_portable_and_wheel_sources(self):
        from proxy_workbench.delivery.portable_verify import SOURCE, STATIC

        files = {path.relative_to(ROOT).as_posix() for path in package_files.files().values()}
        self.assertIn('proxy_workbench/unblock/nodes/formats.py', files)
        self.assertEqual({name for name in files if not SOURCE.fullmatch(name) and name not in STATIC}, set())
        # The launcher, its note and the requirements belong to the portable archive alone.
        self.assertEqual(STATIC - files, {'LICENSE', 'requirements.txt', 'packaging/linux_portable.py',
                                          'packaging/portable-source.md'})
        staged = self.home / 'wheel'
        BUILDER['stage'](staged, self.assets, desktop=self.desktop)
        self.assertLessEqual(files, {path.relative_to(staged).as_posix() for path in staged.rglob('*')})

    def test_no_partial_output_from_incomplete_or_linked_sources(self):
        for case in (dict(omit='native/local-explanation/main.swift'), dict(extra_link='proxy_workbench/test.py')):
            with self.assertRaises(ValueError):
                self.stage(**case)
            self.assertEqual(list(self.home.iterdir()), [])
