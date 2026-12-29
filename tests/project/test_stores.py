"""Tests for store-ready packages, 24-language listings, graphics, answers, and guides."""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
from pathlib import Path
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
import zipfile

from proxy_workbench.workspace.yaml import loads_yaml

ROOT = Path(__file__).resolve().parents[2]
STORES = ROOT / 'packaging' / 'stores'
PACKAGES = STORES / 'packages'
EXT_DIR = ROOT / 'extensions' / 'browser'


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_extension = _load('_t_build_extension', ROOT / 'packaging' / 'build_extension.py')
png_check = _load('_t_png_check', STORES / 'png_check.py')
lint_extension = _load('_t_lint_extension', STORES / 'lint_extension.py')
generate_listings = _load('_t_generate_listings', STORES / 'generate_listings.py')
forms = _load('_t_store_forms', STORES / 'forms.py')


def _repack_zip(src_zip: Path, mutator) -> bytes:
    """Copy archive members into memory, letting `mutator(dict)` tamper with them."""
    with zipfile.ZipFile(src_zip, 'r') as zf:
        items = {name: zf.read(name) for name in zf.namelist()}
    mutator(items)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for name, data in sorted(items.items()):
            zf.writestr(name, data)
    return buf.getvalue()


class StoreExtensionBuildTests(unittest.TestCase):
    def test_store_archives_match_fresh_reproducible_build_and_checksums(self):
        sums_text = (PACKAGES / 'SHA256SUMS').read_text(encoding='utf-8').strip().splitlines()
        sums = {}
        for line in sums_text:
            digest, name = line.split()
            sums[name] = digest

        for target in build_extension.TARGETS:
            with self.subTest(target):
                zip_name = f'proxy-workbench-extension-{target}-store.zip'
                zip_path = PACKAGES / zip_name
                self.assertTrue(zip_path.is_file(), f'missing {zip_path}')
                actual_bytes = zip_path.read_bytes()
                fresh_bytes = build_extension.build_zip_bytes(
                    build_extension.collect_target_payloads(target, store=True), store=True
                )
                self.assertEqual(actual_bytes, fresh_bytes)
                with zipfile.ZipFile(zip_path) as archive:
                    self.assertTrue(all(info.compress_type == zipfile.ZIP_STORED for info in archive.infolist()))
                digest = hashlib.sha256(actual_bytes).hexdigest()
                self.assertEqual(sums.get(zip_name), digest)

                report = lint_extension.lint_archive(zip_path, target=target, store=True)
                self.assertTrue(report['ok'], report['errors'])
                self.assertEqual(report['warnings'], [])
                self.assertEqual(report['locales'], 24)

    def test_store_mode_strips_test_csp_and_adds_firefox_data_collection(self):
        chrome_manifest = json.loads(
            dict(build_extension.collect_target_payloads('chrome', store=True))['manifest.json']
        )
        chrome_csp = chrome_manifest['content_security_policy']['extension_pages']
        for tok in build_extension.STORE_CSP_STRIP_TOKENS:
            self.assertNotIn(tok, chrome_csp)
        self.assertIn('https://api64.ipify.org', chrome_csp)
        self.assertIn('https://www.gstatic.com', chrome_csp)

        ff_manifest = json.loads(
            dict(build_extension.collect_target_payloads('firefox', store=True))['manifest.json']
        )
        self.assertEqual(ff_manifest['manifest_version'], 2)
        ff_csp = ff_manifest['content_security_policy']
        self.assertIsInstance(ff_csp, str)
        self.assertIn('https://api64.ipify.org', ff_csp)
        self.assertIn('https://www.gstatic.com', ff_csp)
        for tok in build_extension.STORE_CSP_STRIP_TOKENS:
            self.assertNotIn(tok, ff_csp)
        self.assertEqual(
            ff_manifest['browser_specific_settings']['gecko']['data_collection_permissions'],
            {'required': ['none']},
        )

        # Default non-store build keeps existing manifest unchanged.
        ff_default = json.loads(
            dict(build_extension.collect_target_payloads('firefox'))['manifest.json']
        )
        self.assertNotIn('data_collection_permissions', ff_default['browser_specific_settings']['gecko'])
        self.assertIn('https://*.test', ff_default['content_security_policy'])

    def test_popup_links_are_only_ours_and_open_by_a_click(self):
        chrome_zip = PACKAGES / 'proxy-workbench-extension-chrome-store.zip'
        with zipfile.ZipFile(chrome_zip) as archive:
            html = archive.read('shared/popup.html').decode('utf-8')
        self.assertEqual(sorted(re.findall(r'href="(https://[^"]+)"', html)),
                         ['https://proxyworkbench.com/', 'https://t.me/ProxyWorkbench', 'https://t.me/ProxyWorkbenchBot'])

        def evil_link(items):
            items['shared/popup.html'] += b'<a href="https://evil.example/" target="_blank" rel="noopener noreferrer">x</a>\n'

        def plain_link(items):      # a link that would also be fetched or opened without the safe attributes
            items['shared/popup.html'] += b'<a href="https://t.me/Other">x</a>\n'

        for label, mutator in (('evil', evil_link), ('plain', plain_link)):
            with self.subTest(label):
                rep = lint_extension.lint_archive(_repack_zip(chrome_zip, mutator), target='chrome', store=True)
                self.assertFalse(rep['ok'])
                self.assertTrue(any('Unexpected URL literal' in e for e in rep['errors']), rep['errors'])

    def test_linter_rejects_remote_code_bad_permissions_and_bad_assets(self):
        chrome_zip = PACKAGES / 'proxy-workbench-extension-chrome-store.zip'
        firefox_zip = PACKAGES / 'proxy-workbench-extension-firefox-store.zip'

        def add_eval(items):
            items['shared/constants.js'] += b'\neval("1+1");\n'

        def add_inner_html(items):
            items['shared/popup.js'] += b'\ndocument.body.innerHTML = "x";\n'

        def add_remote_script(items):
            items['shared/popup.html'] += b'<script src="https://evil.example/a.js"></script>\n'

        def widen_chrome_perms(items):
            m = json.loads(items['manifest.json'])
            m['permissions'].append('tabs')
            m['host_permissions'].append('<all_urls>')
            items['manifest.json'] = json.dumps(m).encode('utf-8')

        def add_update_url(items):
            m = json.loads(items['manifest.json'])
            m['update_url'] = 'https://evil.example/update.xml'
            items['manifest.json'] = json.dumps(m).encode('utf-8')

        def add_test_csp(items):
            m = json.loads(items['manifest.json'])
            m['content_security_policy']['extension_pages'] += ' https://*.test'
            items['manifest.json'] = json.dumps(m).encode('utf-8')

        def oversized_name(items):
            loc = json.loads(items['_locales/en/messages.json'])
            loc['ext_name']['message'] = 'A' * 51
            items['_locales/en/messages.json'] = json.dumps(loc).encode('utf-8')

        def corrupt_icon(items):
            items['icons/icon-128.png'] = b'not-a-png'

        def unused_permission(items):
            for name in items:
                if name.endswith('.js'):
                    items[name] = items[name].replace(b'alarms.create', b'alarms.get')

        def api_without_permission(items):
            items['shared/popup.js'] += b'\nchrome.cookies.getAll({});\n'

        def new_power(items):
            m = json.loads(items['manifest.json'])
            m['content_scripts'] = [{'matches': ['https://example.org/*'], 'js': ['shared/popup.js']}]
            items['manifest.json'] = json.dumps(m).encode('utf-8')

        def covered_hosts(items):
            m = json.loads(items['manifest.json'])
            m['host_permissions'].append('<all_urls>')
            items['manifest.json'] = json.dumps(m).encode('utf-8')

        def key_twice(items):
            items['_locales/en/messages.json'] = items['_locales/en/messages.json'].replace(
                b'{', b'{ "connect": { "message": "x" },', 1)

        def reserved_name(items):
            items['_notes.json'] = b'{}'

        def foreign_file(items):
            items['shared/tool.wasm'] = b'x'

        for label, mutator, expected_fragment in (
            ('eval', add_eval, 'eval'),
            ('innerHTML', add_inner_html, 'inner_html'),
            ('remote_script', add_remote_script, 'Remote or data script'),
            ('widen_perms', widen_chrome_perms, 'tabs'),
            ('update_url', add_update_url, 'update_url'),
            ('test_csp', add_test_csp, 'test-only origin'),
            ('oversized_name', oversized_name, 'ext_name length'),
            ('corrupt_icon', corrupt_icon, 'Invalid icon PNG'),
            ('unused_permission', unused_permission, 'Permission alarms is not used'),
            ('api_without_permission', api_without_permission, 'uses cookies without its permission'),
            ('new_power', new_power, 'Unexpected key in manifest.json: content_scripts'),
            ('covered_hosts', covered_hosts, 'already covers https://www.gstatic.com/generate_204'),
            ('key_twice', key_twice, 'is written twice'),
            ('reserved_name', reserved_name, 'keep names that start with "_"'),
            ('foreign_file', foreign_file, 'Unexpected type of file'),
        ):
            with self.subTest(label):
                bad = _repack_zip(chrome_zip, mutator)
                rep = lint_extension.lint_archive(bad, target='chrome', store=True)
                self.assertFalse(rep['ok'])
                self.assertTrue(any(expected_fragment in e for e in rep['errors']), rep['errors'])

        # Missing Firefox data_collection_permissions must fail store lint.
        def drop_dcp(items):
            m = json.loads(items['manifest.json'])
            del m['browser_specific_settings']['gecko']['data_collection_permissions']
            items['manifest.json'] = json.dumps(m).encode('utf-8')

        ff_bad = _repack_zip(firefox_zip, drop_dcp)
        rep = lint_extension.lint_archive(ff_bad, target='firefox', store=True)
        self.assertFalse(rep['ok'])
        self.assertTrue(any('data_collection_permissions' in e for e in rep['errors']), rep['errors'])

        # Symlink entry and path traversal must fail.
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as zf:
            info = zipfile.ZipInfo('../evil.js')
            zf.writestr(info, b'x')
        rep = lint_extension.lint_archive(buf.getvalue(), target='chrome', store=True)
        self.assertFalse(rep['ok'])
        self.assertTrue(any('Unsafe ZIP path' in e for e in rep['errors']), rep['errors'])

        buf2 = io.BytesIO()
        with zipfile.ZipFile(buf2, 'w') as zf:
            info = zipfile.ZipInfo('link.js')
            info.external_attr = 0o120777 << 16
            zf.writestr(info, b'/etc/passwd')
        rep = lint_extension.lint_archive(buf2.getvalue(), target='chrome', store=True)
        self.assertFalse(rep['ok'])
        self.assertTrue(any('Symlink entry refused' in e for e in rep['errors']), rep['errors'])


class StoreListingsTests(unittest.TestCase):
    def test_all_six_stores_have_24_valid_locales_and_match_fastlane(self):
        for store_name in generate_listings.LIMITS:
            with self.subTest(store=store_name):
                path = STORES / store_name / 'listings.json'
                self.assertTrue(path.is_file(), f'missing {path}')
                data = json.loads(path.read_text(encoding='utf-8'))
                errors = generate_listings.validate_listings(store_name, data)
                self.assertEqual(errors, [], f'{store_name} errors: {errors}')
                self.assertEqual(len(data), 24)

        fdroid = json.loads((STORES / 'fdroid' / 'listings.json').read_text(encoding='utf-8'))
        fastlane_root = STORES / 'fdroid' / 'fastlane' / 'metadata' / 'android'
        for bcp47, entry in fdroid.items():
            loc_dir = fastlane_root / bcp47
            self.assertEqual((loc_dir / 'title.txt').read_text(encoding='utf-8').rstrip('\n'), entry['title'])
            self.assertEqual(
                (loc_dir / 'short_description.txt').read_text(encoding='utf-8').rstrip('\n'),
                entry['short_description'],
            )
            self.assertEqual(
                (loc_dir / 'full_description.txt').read_text(encoding='utf-8').rstrip('\n'),
                entry['full_description'],
            )

    def test_listing_validator_rejects_over_limit_and_missing_locale(self):
        data = json.loads((STORES / 'google-play' / 'listings.json').read_text(encoding='utf-8'))
        bad = json.loads(json.dumps(data))
        bad['en-US']['short_description'] = 'X' * 81
        errs = generate_listings.validate_listings('google-play', bad)
        self.assertTrue(any('short_description' in e for e in errs), errs)

        bad2 = json.loads(json.dumps(data))
        del bad2['ru-RU']
        errs2 = generate_listings.validate_listings('google-play', bad2)
        self.assertTrue(any('missing locales' in e for e in errs2), errs2)


    def test_extension_descriptions_are_sentences_of_the_translated_guide(self):
        for store_name in generate_listings.EXTENSION_STORES:
            data = json.loads((STORES / store_name / 'listings.json').read_text(encoding='utf-8'))
            for readme_code, ext_code, _ in generate_listings.LOCALES:
                with self.subTest(store=store_name, lang=ext_code):
                    lead, use, know = generate_listings._guide(readme_code)
                    text = data[ext_code]['description']
                    for line in (lead, *use, *know[:5], *know[6:]):
                        self.assertIn(line, text)

    def test_edge_refuses_short_texts_other_browsers_and_long_search_words(self):
        data = json.loads((STORES / 'edge-addons' / 'listings.json').read_text(encoding='utf-8'))
        for field, value, fragment in (
            ('description', 'Too short. ' * 9, 'must be 250..10000'),
            ('description', 'Works in Firefox as well. ' * 12, 'no other browser'),
            ('search_terms', ['x' * 31], 'at most 7 terms'),
            ('store_language', '', 'say which language of the store'),
        ):
            with self.subTest(field=field, fragment=fragment):
                bad = json.loads(json.dumps(data))
                bad['en'][field] = value
                self.assertTrue(any(fragment in e for e in generate_listings.validate_listings('edge-addons', bad)))

    def test_the_store_languages_are_known(self):
        known = {code: sum(1 for entry in json.loads((STORES / code / 'listings.json').read_text(encoding='utf-8')).values()
                           if entry['store_language']) for code in generate_listings.EXTENSION_STORES}
        self.assertEqual(known, {'chrome-web-store': 19, 'firefox-addons': 15, 'edge-addons': 24})


class StoreFormsTests(unittest.TestCase):
    def test_forms_fit_the_manifests_and_answers_are_written_from_them(self):
        self.assertEqual(forms.check(), [])
        for store, (folder, _, _) in forms.STORES.items():
            with self.subTest(store):
                self.assertEqual((STORES / folder / 'answers.md').read_text(encoding='utf-8'), forms.answers(store),
                                 'Run python3 packaging/stores/forms.py')

    def test_a_permission_without_a_reason_and_a_long_text_are_refused(self):
        for change, fragment in (
            (lambda f: f['permissions'].pop('alarms'), 'has no reason for it'),
            (lambda f: f['permissions'].update(tabs={'chrome': 'x', 'ru': 'x'}), 'does not ask for it'),
            (lambda f: f['hosts']['chrome'].pop('<all_urls>'), 'only in one of'),
            (lambda f: f['purpose'].update(en='x' * 1001), 'the form takes 1000'),
            (lambda f: f['permissions']['proxy'].update(ru=''), 'no Russian meaning'),
        ):
            with self.subTest(fragment):
                bad = forms.load()
                change(bad)
                self.assertTrue(any(fragment in e for e in forms.check(bad)), forms.check(bad))

    def test_answers_admit_what_the_extension_keeps_and_sends(self):
        types = forms.load()['data']['types']
        self.assertEqual({name for name, (yes, _) in types.items() if yes},
                         {'Authentication information', 'Location', 'Web history'})
        self.assertEqual(len(types), 9)
        for page, heading in (('privacy.md', '## Browser extension'), ('privacy.ru.md', '<a id="browser-extension"></a>')):
            text = (ROOT / 'docs' / page).read_text(encoding='utf-8')
            self.assertIn(heading, text)
            section = text.split(heading, 1)[1]
            for word in ('Limited Use', 'raw.githubusercontent.com', 'raw.githack.com', 'cdn.jsdelivr.net',
                         'www.gstatic.com', 'api64.ipify.org', 'contact@proxyworkbench.com'):
                self.assertIn(word, section)

    def test_the_folder_for_sending_holds_everything_and_asks_nothing_from_the_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            page = forms.write_ready(Path(tmp) / 'stores')
            text = page.read_text(encoding='utf-8')
            self.assertNotRegex(text, r'(?:src|href)="https?:')
            for store, (_, browser, _) in forms.STORES.items():
                here = page.parent / store
                name = f'proxy-workbench-extension-{browser}-store.zip'
                self.assertEqual((here / name).read_bytes(), (PACKAGES / name).read_bytes())
                for picture in forms.PICTURES[store]:
                    self.assertTrue((here / picture).is_file(), picture)
                self.assertTrue((here / 'texts' / 'ru.txt').is_file())
            for link in re.findall(r'(?:src|href)="([^"#]+)"', text):
                self.assertTrue((page.parent / link).exists(), link)


class StoreAssetsTests(unittest.TestCase):
    def test_png_checker_rejects_corrupt_bytes(self):
        with self.assertRaises(ValueError):
            png_check.inspect_png(b'not a png')
        with self.assertRaises(ValueError):
            png_check.inspect_png((EXT_DIR / 'icons' / 'icon-16.png').read_bytes() + b'junk')

    def test_all_store_graphics_have_exact_dimensions_and_color_modes(self):
        ext_dir = STORES / 'assets' / 'extension'
        desk_dir = STORES / 'assets' / 'desktop'
        fastlane = STORES / 'fdroid' / 'fastlane' / 'metadata' / 'android'

        checks = [
            (ext_dir / 'icon-128.png', 128, 128, None, 1_000_000),
            (ext_dir / 'logo-300.png', 300, 300, None, 5_000_000),
            (ext_dir / 'promo-small-440x280.png', 440, 280, False, 5_000_000),
            (ext_dir / 'promo-marquee-1400x560.png', 1400, 560, False, 5_000_000),
            *((folder / name, 1280, 800, False, 5_000_000) for folder in (ext_dir, ext_dir / 'ru') for name in forms.SHOTS),
            (desk_dir / 'logo-300.png', 300, 300, None, 50_000_000),
            (desk_dir / 'shot-01-vpn-1366x768.png', 1366, 768, False, 50_000_000),
            (desk_dir / 'shot-02-proxies-1366x768.png', 1366, 768, False, 50_000_000),
            (desk_dir / 'shot-03-countries-1366x768.png', 1366, 768, False, 50_000_000),
            (desk_dir / 'shot-04-gateway-1366x768.png', 1366, 768, False, 50_000_000),
            (fastlane / 'en-US' / 'images' / 'icon.png', 512, 512, None, 1_024_000),
            (fastlane / 'en-US' / 'images' / 'featureGraphic.png', 1024, 500, False, 8_000_000),
        ]
        for loc in ('en-US', 'ru-RU'):
            for name in ('01-connected.png', '02-countries.png', '03-own-proxy.png'):
                checks.append((fastlane / loc / 'images' / 'phoneScreenshots' / name, 1080, 1920, False, 8_000_000))

        for path, w, h, want_alpha, max_bytes in checks:
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                self.assertTrue(path.is_file(), f'missing {path}')
                info = png_check.inspect_png(path)
                self.assertEqual((info['width'], info['height']), (w, h))
                self.assertGreater(info['bytes'], 1024)
                self.assertLessEqual(info['bytes'], max_bytes)
                if want_alpha is False:
                    self.assertFalse(info['has_alpha'], f'{path} must not have an alpha channel')
                    self.assertEqual(info['color_type'], 2)


class StoreConfigsAndDocsTests(unittest.TestCase):
    def test_permission_answers_cover_every_manifest_permission(self):
        chrome = json.loads((EXT_DIR / 'manifest.chrome.json').read_text(encoding='utf-8'))
        chrome_ans = (STORES / 'chrome-web-store' / 'answers.md').read_text(encoding='utf-8')
        edge_ans = (STORES / 'edge-addons' / 'answers.md').read_text(encoding='utf-8')
        for perm in (
            *chrome['permissions'],
            *chrome['optional_permissions'],
            *chrome['optional_host_permissions'],
        ):
            self.assertIn(perm, chrome_ans, f'Chrome answers missing {perm}')
            self.assertIn(perm, edge_ans, f'Edge answers missing {perm}')
        for host in chrome['host_permissions']:
            self.assertIn(host, chrome_ans, f'Chrome answers missing host {host}')

        ff = json.loads((EXT_DIR / 'manifest.firefox.json').read_text(encoding='utf-8'))
        ff_ans = (STORES / 'firefox-addons' / 'answers.md').read_text(encoding='utf-8')
        for perm in (*ff['permissions'], *ff['optional_permissions']):
            self.assertIn(perm, ff_ans, f'Firefox answers missing {perm}')

        ns = '{http://schemas.android.com/apk/res/android}'
        tree = ET.parse(ROOT / 'native' / 'android-vpn' / 'AndroidManifest.xml')
        android_ans = (STORES / 'google-play' / 'answers.md').read_text(encoding='utf-8')
        for el in tree.getroot().findall('uses-permission'):
            name = el.attrib[f'{ns}name']
            self.assertIn(name, android_ans, f'Google Play answers missing {name}')

    def test_fdroid_yaml_and_ms_store_config_parse(self):
        text = (STORES / 'fdroid' / 'org.proxyworkbench.vpn.yml').read_text(encoding='utf-8')
        # The workspace reader requires shell commands and regular expressions to be quoted.
        text = re.sub(r'(?m)^( +\- |UpdateCheckMode: )((?:echo |export |Tags ).+)$',
                      lambda m: m[1] + json.dumps(m[2]), text)
        recipe = loads_yaml(text)
        self.assertEqual(recipe['License'], 'GPL-3.0-only')
        self.assertEqual(recipe['RepoType'], 'git')
        self.assertIn('export WITHOUT_TOR=1', recipe['Builds'][0]['build'])

        ms_cfg = json.loads((STORES / 'microsoft-store' / 'package-config.json').read_text(encoding='utf-8'))
        self.assertEqual(ms_cfg['installer_type'], 'exe')
        self.assertTrue(ms_cfg['per_user_install'])
        self.assertFalse(ms_cfg['requires_admin'])
        for rel in (ms_cfg['assets']['logo_300'], *ms_cfg['assets']['screenshots']):
            self.assertTrue((STORES / 'microsoft-store' / rel).resolve().is_file(), rel)

    def test_russian_guides_style_and_no_personal_email(self):
        guide_paths = [
            STORES / 'README.ru.md',
            *(STORES / name / 'steps.ru.md' for name in generate_listings.LIMITS),
            *(STORES / name / 'answers.md' for name in generate_listings.LIMITS),
        ]
        # The number of the extension and the public address of the project are not personal.
        email_re = re.compile(r'(?!contact@proxyworkbench\.com)\b[A-Za-z0-9._%+-]+@(?!proxy-workbench\.org)[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
        for path in guide_paths:
            with self.subTest(path=path.relative_to(ROOT).as_posix()):
                text = path.read_text(encoding='utf-8')
                self.assertNotIn('\u2014', text, f'em-dash in {path}')
                self.assertIsNone(email_re.search(text), f'email address in {path}')
                if path.name.endswith('.ru.md'):
                    self.assertIn('спросите ИИ или напишите проекту', text)


if __name__ == '__main__':
    unittest.main()
