"""Public imports and artifact integrity across flat and grouped installations."""
import hashlib
from io import BytesIO
import importlib
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from proxy_workbench import pipx_update, portable_verify
from tests.test_wheel_tools131 import sample_wheel, verify


MODULES = {'group': 'group', 'import': 'migration', 'inventory': 'inventory',
           'port': 'port', 'profiles': 'profiles', 'saved': 'saved'}


class ScrapoxyPackage(unittest.TestCase):
    def test_legacy_imports_reference_same_module(self):
        for old, new in MODULES.items():
            with self.subTest(module=old):
                modern = importlib.import_module('proxy_workbench.scrapoxy.' + new)
                self.assertIs(modern, importlib.import_module('proxy_workbench.scrapoxy_' + old))

    def test_flat_rollback_hash_stays_identical_and_nested_bytes_are_covered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            shim = root / 'scrapoxy_group.py'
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
        shim = 'proxy_workbench/scrapoxy_group.py'
        flat[shim] = (Path(pipx_update.__file__).parent / 'scrapoxy_group.py').read_bytes()
        with self.assertRaisesRegex(ValueError, 'missing'):
            inspect(flat)
        for name in v.SCRAPOXY:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'missing'):
                inspect({k: val for k, val in files.items() if k != name})
        with self.assertRaisesRegex(ValueError, 'unexpected'):
            inspect({**files, 'proxy_workbench/scrapoxy/extra.py': b'no'})

    def test_wheel_refuses_missing_and_unlisted_nested_modules(self):
        # Reconstruct the legacy flat layout; turning a single legacy module
        # into its shim must make this previously valid artifact fail closed.
        def flat_wheel(shim):
            out = BytesIO()
            alias = 'proxy_workbench/scrapoxy_import.py'
            with ZipFile(sample_wheel()) as src, ZipFile(out, 'w') as dst:
                for name in src.namelist():
                    if name not in portable_verify.SCRAPOXY:
                        data = src.read(name)
                        if name == alias and shim:
                            data = (Path(pipx_update.__file__).parent / 'scrapoxy_import.py').read_bytes()
                        dst.writestr(name, data)
            return out
        self.assertTrue(verify(flat_wheel(False)))
        with self.assertRaisesRegex(ValueError, 'absent'):
            verify(flat_wheel(True))
        for name in portable_verify.SCRAPOXY | {'proxy_workbench/scrapoxy_import.py'}:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'absent'):
                verify(sample_wheel(omit=name))
        with self.assertRaisesRegex(ValueError, 'unexpected'):
            verify(sample_wheel(extra='proxy_workbench/scrapoxy/extra.py'))
