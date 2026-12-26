"""Reproducibility and hygiene tests for packaging/build_extension.py."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shutil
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
                    self.assertEqual(manifest['default_locale'], 'en')
                    self.assertEqual(manifest['name'], '__MSG_ext_name__')
                    self.assertEqual(manifest['description'], '__MSG_ext_description__')
                    action = manifest.get('action') or manifest.get('browser_action')
                    self.assertEqual(action['default_title'], '__MSG_ext_name__')
                    for code in builder.EXPECTED_LOCALES:
                        self.assertIn(f'_locales/{code}/messages.json', names)
                    if a1['target'] == 'chrome':
                        self.assertEqual(manifest['manifest_version'], 3)
                        self.assertEqual(manifest['version_name'], rep1['version'])
                    else:
                        self.assertEqual(manifest['manifest_version'], 2)
                        self.assertNotIn('action', manifest)
                        self.assertEqual(manifest['browser_action']['default_popup'], 'shared/popup.html')
                        self.assertIs(manifest['background']['persistent'], True)
                        self.assertEqual(manifest['browser_specific_settings']['gecko']['strict_min_version'], '109.0')
                        self.assertNotIn('host_permissions', manifest)
                        self.assertEqual(manifest['permissions'], [
                            'proxy', 'storage', 'alarms', 'privacy',
                            'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/*',
                            'https://raw.githack.com/DavidVoitenko/proxy-workbench/*',
                            'https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/*',
                            'https://www.gstatic.com/generate_204', '<all_urls>',
                        ])
                        self.assertEqual(manifest['optional_permissions'], ['webRequest', 'webRequestBlocking'])
                        for script in manifest['background']['scripts']:
                            self.assertIn(script, names)
                        self.assertEqual(manifest['version'], rep1['version'])

                    unpacked = Path(a1['unpacked_dir'])
                    for name in names:
                        self.assertEqual((unpacked / name).read_bytes(), zf.read(name))

    def test_popup_features_ship_without_broadening_required_host_access(self):
        import re

        for target in builder.TARGETS:
            with self.subTest(target):
                files = dict(builder.collect_target_payloads(target))
                manifest = json.loads(files['manifest.json'])
                html = files['shared/popup.html'].decode()
                scripts = re.findall(r'<script src="([^"]+)"', html)
                self.assertIn('rules.js', scripts)
                self.assertIn('visibility.js', scripts)
                self.assertLess(scripts.index('pac.js'), scripts.index('rules.js'))
                for name in scripts:
                    self.assertIn('shared/' + name, files)
                self.assertNotIn('tabs', manifest['permissions'])
                self.assertNotIn('webRequest', manifest['permissions'])
                self.assertNotIn('webRequestBlocking', manifest['permissions'])
                self.assertIn('https://api64.ipify.org', str(manifest['content_security_policy']))
                if target == 'chrome':
                    self.assertEqual(manifest['minimum_chrome_version'], '108')
                    self.assertIn('activeTab', manifest['permissions'])
                    self.assertNotIn('<all_urls>', manifest['host_permissions'])
                    self.assertIn('<all_urls>', manifest['optional_host_permissions'])
                    self.assertEqual(set(manifest['optional_permissions']), {'webRequest', 'webRequestAuthProvider'})
                for lang in builder.EXPECTED_LOCALES:
                    strings = json.loads(files[f'_locales/{lang}/messages.json'])
                    for key in ('only_tab', 'only_site', 'direct_warning', 'group_video', 'group_ai', 'group_social',
                                'import_rules', 'domains_only', 'add_rules', 'invalid_rules', 'skipped', 'visibility',
                                'rtc_limit', 'check_note', 'check_ip', 'unavailable', 'err_auth_required', 'err_invalid_scope'):
                        self.assertIn(key, strings, lang)

    def test_manifest_versions_and_localized_button_are_checked_per_browser(self):
        for target, wrong, button in (('firefox', 3, 'browser_action'), ('chrome', 2, 'action')):
            with self.subTest(target):
                doc = json.loads((EXT_DIR / f'manifest.{target}.json').read_bytes())
                doc[button]['default_title'] = '__MSG_absent__'
                with self.assertRaisesRegex(ValueError, 'absent'):
                    builder._validate_manifest_locales(json.dumps(doc).encode(), target,
                                                       {'ext_name': {}, 'ext_description': {}})
                doc['manifest_version'] = wrong
                with self.assertRaisesRegex(ValueError, 'manifest_version'):
                    builder._prepare_manifest(json.dumps(doc).encode(), target, '4.5.0')

    def test_chrome_numeric_version_mapping(self):
        self.assertEqual(builder.chrome_numeric_version('4.0.0'), '4.0.0.65535')
        self.assertEqual(builder.chrome_numeric_version('4.0.0a3'), '4.0.0.10003')
        self.assertEqual(builder.chrome_numeric_version('4.0.0b7'), '4.0.0.20007')
        self.assertEqual(builder.chrome_numeric_version('4.0.0rc1'), '4.0.0.30001')

    def test_both_extensions_and_the_published_archives_carry_the_version(self):
        """Forgotten twice: once in the second extension, once in the first field of Chrome."""
        from proxy_workbench.base.branding import PRODUCT_VERSION as version
        chrome = {'version': builder.chrome_numeric_version(version), 'version_name': version}
        for path, wanted in ((EXT_DIR / 'manifest.chrome.json', chrome), (EXT_DIR / 'manifest.firefox.json', {'version': version}),
                             (ROOT / 'integrations/browser/chrome/manifest.json', chrome),
                             (ROOT / 'integrations/browser/firefox/manifest.json', {'version': version})):
            with self.subTest(path.relative_to(ROOT).as_posix()):
                self.assertEqual({key: json.loads(path.read_text(encoding='utf-8')).get(key) for key in wanted}, wanted)
        for name, wanted in (('chrome', chrome), ('firefox', {'version': version})):
            with self.subTest(name), zipfile.ZipFile(ROOT / f'docs/assets/extension/proxy-workbench-extension-{name}.zip') as archive:
                manifest = json.loads(archive.read('manifest.json'))
                self.assertEqual({key: manifest.get(key) for key in wanted}, wanted)

    def _copy_ext(self, dest: Path) -> Path:
        copy = dest / 'browser'
        shutil.copytree(EXT_DIR, copy)
        return copy

    def test_builder_includes_every_locale_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = self._copy_ext(root)
            extra_dir = src / '_locales' / 'sv'
            extra_dir.mkdir()
            shutil.copyfile(src / '_locales' / 'en' / 'messages.json', extra_dir / 'messages.json')
            out = root / 'out'
            rep = io.StringIO()
            self.assertEqual(
                builder.main(['--target', 'all', '--source', str(src), '--out', str(out)], stdout=rep),
                0,
            )
            data = json.loads(rep.getvalue())
            for art in data['artifacts']:
                with zipfile.ZipFile(art['zip']) as zf:
                    self.assertIn('_locales/sv/messages.json', zf.namelist())

    def test_builder_refuses_missing_locale(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = self._copy_ext(root)
            shutil.rmtree(src / '_locales' / 'de')
            with self.assertRaisesRegex(ValueError, 'Missing required locale.*de'):
                builder.collect_target_payloads('chrome', source_dir=src)

    def test_builder_refuses_mismatched_keys_placeholders_and_sizes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # Missing key
            src_missing = self._copy_ext(root / 'missing')
            p = src_missing / '_locales' / 'pl' / 'messages.json'
            doc = json.loads(p.read_text(encoding='utf-8'))
            del doc['save']
            p.write_text(json.dumps(doc), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'keys mismatch'):
                builder.collect_target_payloads('chrome', source_dir=src_missing)

            # Extra key
            src_extra = self._copy_ext(root / 'extra')
            p = src_extra / '_locales' / 'tr' / 'messages.json'
            doc = json.loads(p.read_text(encoding='utf-8'))
            doc['unexpected_extra'] = {'message': 'hello'}
            p.write_text(json.dumps(doc), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'keys mismatch'):
                builder.collect_target_payloads('firefox', source_dir=src_extra)

            # Placeholder token mismatch in message text
            src_tok = self._copy_ext(root / 'tok')
            p = src_tok / '_locales' / 'fr' / 'messages.json'
            doc = json.loads(p.read_text(encoding='utf-8'))
            doc['status_searching']['message'] = 'Checking proxy $1'
            p.write_text(json.dumps(doc), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Placeholder tokens mismatch'):
                builder.collect_target_payloads('chrome', source_dir=src_tok)

            # Placeholder definition mismatch
            src_def = self._copy_ext(root / 'pdef')
            p = src_def / '_locales' / 'es' / 'messages.json'
            doc = json.loads(p.read_text(encoding='utf-8'))
            doc['list_meta']['placeholders'] = {'1': {'content': '$2'}}
            p.write_text(json.dumps(doc), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Placeholder definitions mismatch'):
                builder.collect_target_payloads('chrome', source_dir=src_def)

            # Empty message
            src_empty = self._copy_ext(root / 'empty')
            p = src_empty / '_locales' / 'de' / 'messages.json'
            doc = json.loads(p.read_text(encoding='utf-8'))
            doc['save']['message'] = '   '
            p.write_text(json.dumps(doc), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Empty message'):
                builder.collect_target_payloads('chrome', source_dir=src_empty)

            # Oversized description
            src_desc = self._copy_ext(root / 'desc')
            p = src_desc / '_locales' / 'it' / 'messages.json'
            doc = json.loads(p.read_text(encoding='utf-8'))
            doc['ext_description']['message'] = 'x' * (builder.MAX_EXT_DESC_CHARS + 1)
            p.write_text(json.dumps(doc), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'ext_description exceeds'):
                builder.collect_target_payloads('chrome', source_dir=src_desc)

            # Oversized ext_name
            src_name = self._copy_ext(root / 'name')
            p = src_name / '_locales' / 'ja' / 'messages.json'
            doc = json.loads(p.read_text(encoding='utf-8'))
            doc['ext_name']['message'] = 'x' * (builder.MAX_EXT_NAME_CHARS + 1)
            p.write_text(json.dumps(doc), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'ext_name exceeds'):
                builder.collect_target_payloads('chrome', source_dir=src_name)

            # Oversized locale file
            src_big = self._copy_ext(root / 'big')
            p = src_big / '_locales' / 'ko' / 'messages.json'
            raw = p.read_text(encoding='utf-8')
            p.write_text(raw + (' ' * builder.MAX_LOCALE_BYTES), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'file size out of range'):
                builder.collect_target_payloads('chrome', source_dir=src_big)

    def test_locales_and_guides_follow_plain_style_rules(self):
        locale_dirs = sorted(p.name for p in (EXT_DIR / '_locales').iterdir() if p.is_dir())
        self.assertEqual(locale_dirs, sorted(builder.EXPECTED_LOCALES))
        locale_files = [EXT_DIR / '_locales' / code / 'messages.json' for code in builder.EXPECTED_LOCALES]
        files = [
            *locale_files,
            EXT_DIR / 'README.md',
            ROOT / 'docs' / 'start' / 'extension.md',
            ROOT / 'docs' / 'start' / 'extension.ru.md',
        ]
        for path in files:
            text = path.read_text(encoding='utf-8')
            self.assertNotIn('!', text, f'exclamation mark in {path}')
            self.assertNotIn('\u2014', text, f'em dash in {path}')
            self.assertNotIn('not tested', text.lower(), f'forbidden phrase in {path}')

        en = json.loads((EXT_DIR / '_locales' / 'en' / 'messages.json').read_text(encoding='utf-8'))
        for code in builder.EXPECTED_LOCALES:
            doc = json.loads((EXT_DIR / '_locales' / code / 'messages.json').read_text(encoding='utf-8'))
            self.assertEqual(set(doc), set(en), f'keys mismatch in {code}')
            builder._validate_locale(
                (EXT_DIR / '_locales' / code / 'messages.json').read_bytes(),
                f'_locales/{code}/messages.json',
                reference=en,
            )


if __name__ == '__main__':
    unittest.main()
