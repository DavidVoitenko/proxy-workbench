"""Canonical imports and artifact integrity across flat and grouped installations."""
import hashlib
from io import BytesIO
import importlib
import os
import runpy
from pathlib import Path
import tempfile
import tomllib
import unittest
from zipfile import ZipFile

from proxy_workbench import pipx_update, portable_verify
from tests.test_wheel_tools131 import sample_wheel, verify


MODULES = {'group': 'group', 'import': 'migration', 'inventory': 'inventory',
           'port': 'port', 'profiles': 'profiles', 'saved': 'saved'}


class ScrapoxyPackage(unittest.TestCase):
    def test_distribution_allowlists_match_the_pilot_package(self):
        # Independent check: a missing file must not disappear from every list unnoticed.
        root = Path(__file__).resolve().parents[1]
        prefix = 'proxy_workbench/scrapoxy/'
        expected = {prefix + name + '.py' for name in ('__init__', *MODULES.values())}
        setup = tomllib.loads((root / 'pyproject.toml').read_text('utf-8'))['tool']['setuptools']
        self.assertIn('proxy_workbench.scrapoxy', setup['packages'])
        staged = {'proxy_workbench/' + name for name in setup['package-data']['proxy_workbench']
                  if name.startswith('scrapoxy/')}
        copies = {arg for line in (root / 'Dockerfile').read_text('utf-8').splitlines()
                  if line.startswith('COPY ') for arg in line.split()[1:-1] if arg.startswith(prefix)}
        context = {line[1:] for line in (root / '.dockerignore').read_text('utf-8').splitlines()
                   if line.startswith('!' + prefix) and line != '!' + prefix}
        sources = {path.relative_to(root).as_posix() for path in (root / prefix).glob('*.py')}
        for label, paths in [('source', sources), ('portable', portable_verify.SCRAPOXY),
                             ('wheel staging', staged), ('Docker COPY', copies), ('Docker context', context)]:
            with self.subTest(allowlist=label):
                self.assertEqual(paths, expected)
        # Exercise the rollback inventory on synthetic files, not on any installed environment.
        if hasattr(os, 'geteuid'):  # pipx rollback checks POSIX ownership
            with tempfile.TemporaryDirectory() as tmp:
                package = Path(tmp).resolve() / 'proxy_workbench'
                (package / 'scrapoxy').mkdir(parents=True)
                for name in expected:
                    (package.parent / name).write_bytes(b'fixture')
                self.assertEqual({'proxy_workbench/' + name for name in pipx_update._module_hashes(package)},
                                 expected)
        # The wheel verifier must require each exact filename, not just allow its directory.
        self.assertTrue(verify(sample_wheel()))
        for name in expected:
            with self.subTest(required_wheel_member=name), self.assertRaisesRegex(ValueError, 'absent'):
                verify(sample_wheel(omit=name))

    def test_generated_allowlists_are_current_and_drift_is_detected(self):
        root = Path(__file__).resolve().parents[1]
        tool = runpy.run_path(str(root / 'packaging/sync_scrapoxy_allowlists.py'))
        self.assertEqual(tool['updates'](root), {})
        with tempfile.TemporaryDirectory() as tmp:
            sandbox = Path(tmp)
            for name in ('pyproject.toml', *tool['generated'](root)):
                dest = sandbox / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes((root / name).read_bytes())
            wheel_check = sandbox / 'packaging/verify_wheel.py'
            original = wheel_check.read_text('utf-8')
            wheel_check.write_text(original.replace("'migration',", "'unlisted',", 1), 'utf-8')
            self.assertEqual(tool['updates'](sandbox), {'packaging/verify_wheel.py': original})
            config = sandbox / 'pyproject.toml'
            config.write_text(config.read_text('utf-8').replace('"scrapoxy/group.py"', '"scrapoxy/*.py"'), 'utf-8')
            with self.assertRaisesRegex(ValueError, 'explicit'):
                tool['updates'](sandbox)

    def test_only_canonical_module_paths_are_available(self):
        for old, new in MODULES.items():
            with self.subTest(module=old):
                self.assertIsNotNone(importlib.import_module('proxy_workbench.scrapoxy.' + new))
                with self.assertRaises(ModuleNotFoundError):
                    importlib.import_module('proxy_workbench.scrapoxy_' + old)

    @unittest.skipUnless(hasattr(os, 'geteuid'), 'pipx rollback requires POSIX ownership')
    def test_flat_rollback_hash_stays_identical_and_nested_bytes_are_covered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            shim = root / '__init__.py'
            shim.write_bytes(b'old implementation')
            self.assertEqual(pipx_update._module_hashes(root),
                             {shim.name: hashlib.sha256(shim.read_bytes()).hexdigest()})
            folder = root / 'scrapoxy'
            folder.mkdir()
            shim.write_bytes((Path(pipx_update.__file__).parent / shim.name).read_bytes())
            for name in ('__init__', *MODULES.values()):
                (folder / (name + '.py')).write_bytes(b'implementation')
            before = pipx_update._module_hashes(root)
            path = folder / 'inventory.py'
            path.write_bytes(b'changed')
            self.assertNotEqual(before, pipx_update._module_hashes(root))
            extra = folder / 'unexpected.py'
            extra.write_bytes(b'x')
            with self.assertRaises(pipx_update.VpnError):
                pipx_update._module_hashes(root)
            extra.unlink()
            path.unlink()
            with self.assertRaises(pipx_update.VpnError):
                pipx_update._module_hashes(root)
            folder.rename(root / 'elsewhere')
            with self.assertRaises(OSError):
                pipx_update._module_hashes(root)

    def test_portable_accepts_legacy_refuses_incomplete_new_and_unknown_paths(self):
        v = portable_verify
        def inspect(files):
            return v.inspect_zip(v.archive_bytes({**files, v.MANIFEST: v.manifest_for(files)}))
        flat = {name: b'old' for name in v.REQUIRED - v.SCRAPOXY}
        self.assertTrue(inspect(flat))
        files = {**flat, **dict.fromkeys(v.SCRAPOXY, b'new')}
        self.assertTrue(inspect(files))
        shim = 'proxy_workbench/__init__.py'
        flat[shim] = (Path(pipx_update.__file__).parent / '__init__.py').read_bytes()
        with self.assertRaisesRegex(ValueError, 'missing'):
            inspect(flat)
        for name in v.SCRAPOXY:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'missing'):
                inspect({k: val for k, val in files.items() if k != name})
        with self.assertRaisesRegex(ValueError, 'unexpected'):
            inspect({**files, 'proxy_workbench/scrapoxy/extra.py': b'no'})

    def test_wheel_refuses_missing_and_unlisted_nested_modules(self):
        # Verify a legacy layout without importing it. A marked current layout
        # may not fall back to those flat paths if its entire package is missing.
        def flat_wheel(grouped):
            out = BytesIO()
            with ZipFile(sample_wheel()) as src, ZipFile(out, 'w') as dst:
                for name in src.namelist():
                    if name not in portable_verify.SCRAPOXY:
                        data = src.read(name)
                        if name == 'proxy_workbench/__init__.py' and grouped:
                            data = (Path(pipx_update.__file__).parent / '__init__.py').read_bytes()
                        dst.writestr(name, data)
                for name in MODULES:
                    dst.writestr(f'proxy_workbench/scrapoxy_{name}.py', b'old implementation')
            return out
        self.assertTrue(verify(flat_wheel(False)))
        with self.assertRaisesRegex(ValueError, 'absent'):
            verify(flat_wheel(True))
        for name in portable_verify.SCRAPOXY:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'absent'):
                verify(sample_wheel(omit=name))
        with self.assertRaisesRegex(ValueError, 'unexpected'):
            verify(sample_wheel(extra='proxy_workbench/scrapoxy/extra.py'))
