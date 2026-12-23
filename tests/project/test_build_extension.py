"""Reproducibility and hygiene tests for packaging/build_extension.py."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
EXT_DIR = ROOT / 'extensions' / 'browser'


def _load_builder():
    spec = importlib.util.spec_from_file_location('build_extension', ROOT / 'packaging' / 'build_extension.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


builder = _load_builder()


class BuildExtensionTests(unittest.TestCase):
    def test_chrome_and_firefox_builds_are_reproducible(self):
        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            out1, out2 = Path(tmp1), Path(tmp2)
            r1 = io.StringIO()
            r2 = io.StringIO()
            self.assertEqual(builder.main(['--target', 'all', '--out', str(out1), '--unpack'], stdout=r1), 0)
            self.assertEqual(builder.main(['--target', 'all', '--out', str(out2), '--unpack'], stdout=r2), 0)

            rep1 = json.loads(r1.getvalue())
            rep2 = json.loads(r2.getvalue())
            self.assertEqual(len(rep1['artifacts']), 2)
            for a1, a2 in zip(rep1['artifacts'], rep2['artifacts']):
                p1, p2 = Path(a1['zip']), Path(a2['zip'])
                b1, b2 = p1.read_bytes(), p2.read_bytes()
                self.assertEqual(b1, b2, f"{a1['target']} ZIP differed between builds")
                self.assertEqual(a1['sha256'], a2['sha256'])
                self.assertEqual(hashlib.sha256(b1).hexdigest(), a1['sha256'])

                with zipfile.ZipFile(p1) as zf:
                    names = zf.namelist()
                    self.assertEqual(names, sorted(names))
                    for info in zf.infolist():
                        self.assertEqual(info.date_time, builder.ZIP_TIME)
                    manifest = json.loads(zf.read('manifest.json').decode('utf-8'))
                    if a1['target'] == 'chrome':
                        self.assertEqual(manifest['manifest_version'], 3)
                        self.assertEqual(manifest['version_name'], rep1['version'])
                    else:
                        self.assertEqual(manifest['manifest_version'], 2)
                        self.assertEqual(manifest['version'], rep1['version'])

                    unpacked = Path(a1['unpacked_dir'])
                    for name in names:
                        self.assertEqual((unpacked / name).read_bytes(), zf.read(name))

    def test_chrome_numeric_version_mapping(self):
        self.assertEqual(builder.chrome_numeric_version('4.0.0'), '4.0.0.65535')
        self.assertEqual(builder.chrome_numeric_version('4.0.0a3'), '4.0.0.10003')
        self.assertEqual(builder.chrome_numeric_version('4.0.0b7'), '4.0.0.20007')
        self.assertEqual(builder.chrome_numeric_version('4.0.0rc1'), '4.0.0.30001')

    def test_locales_and_guides_follow_plain_style_rules(self):
        files = [
            EXT_DIR / '_locales' / 'en' / 'messages.json',
            EXT_DIR / '_locales' / 'ru' / 'messages.json',
            EXT_DIR / 'README.md',
            ROOT / 'docs' / 'start' / 'browser-extension.md',
            ROOT / 'docs' / 'start' / 'browser-extension.ru.md',
        ]
        for path in files:
            text = path.read_text(encoding='utf-8')
            self.assertNotIn('!', text, f'exclamation mark in {path}')
            self.assertNotIn('\u2014', text, f'em dash in {path}')
            self.assertNotIn('not tested', text.lower(), f'forbidden phrase in {path}')

        en = json.loads((EXT_DIR / '_locales' / 'en' / 'messages.json').read_text(encoding='utf-8'))
        ru = json.loads((EXT_DIR / '_locales' / 'ru' / 'messages.json').read_text(encoding='utf-8'))
        self.assertEqual(set(en), set(ru))


if __name__ == '__main__':
    unittest.main()
