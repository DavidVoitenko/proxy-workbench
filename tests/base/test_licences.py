"""Every package names the parts of others, and a part without a known licence ends the build."""
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

from proxy_workbench.base import licences
from tests.unblock.servers import test_unblock_ui as internet
from tests.support.web_support import ROOT, folded

with mock.patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
    import notices


class Report(unittest.TestCase):
    def test_our_own_text_is_the_licence_file(self):
        self.assertEqual(licences.own_text().strip(), (ROOT / 'LICENSE').read_text(encoding='utf-8').strip())

    def test_every_packed_list_has_an_owner_and_words_that_we_pass_on(self):
        rows = licences.lists()
        self.assertGreater(len(rows), 5)
        text = licences.text()
        for row in rows:
            with self.subTest(list=row['name']):
                self.assertIn(row['licence'], licences.TERMS)
                self.assertRegex(row['owner'], r'^Copyright \(c\) \d{4} .')
                self.assertIn(row['owner'], text)
        self.assertIn(licences.BSD, text)

    def test_facts_come_from_places_that_let_us_pass_them_on(self):
        # RIPEstat, where the networks of hosting companies came from before, forbids that in article 3.3 of its terms.
        data = json.loads((ROOT / 'proxy_workbench/unblock/whitelist_data.json').read_text(encoding='utf-8'))
        self.assertEqual((data['hosting']['origin'], data['hosting']['license']), ('https://iptoasn.com/', 'PDDL-1.0'))
        self.assertNotIn('ripe.net', json.dumps({key: value for key, value in data.items() if key != 'sources'}))
        self.assertIn('https://iptoasn.com', licences.facts_text())
        # A licence that only a README names is not shown as if there were a file with it.
        self.assertIn('names this license in its README', licences.list_texts())
        self.assertLessEqual(licences.REMARKS.keys(), {row['source'] for row in licences.lists()})

    def test_the_list_of_the_phone_reads_the_same(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'seeds.json'
            path.write_text('{"sources": [{"id": "a", "homepage": "https://github.com/a/b", "licence": "GPL-3.0"}]}', encoding='utf-8')
            self.assertIn(dict(name='a/b', source='https://github.com/a/b', owner='', licence='GPL-3.0'), licences.lists(path))

    def test_a_copy_without_a_list_says_where_the_libraries_are(self):
        report = licences.report()
        self.assertIsNone(report['parts'])
        self.assertIn(report['core']['version'], licences.text())
        self.assertIn('dist-info', licences.text())
        self.assertNotIn(str(Path.home()), str(report))

    def test_a_package_shows_its_list(self):
        text = notices.render('Title', 'Lead', [notices.Part('b', '1', 'MIT', 'https://b', ['same  text']), notices.Part(
            'A', '', 'Apache-2.0 OR MIT', '', ['same text', 'other | with | three | bars'], 'A remark.')])
        self.assertEqual(text.count('==== '), 2 * 2)            # Two texts, each once.
        self.assertIn('==== 1 ==== A, b 1\n', text)
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, APPDIR=folder):
            path = Path(folder) / 'usr/share/licenses/proxy-workbench' / licences.NAME
            path.parent.mkdir(parents=True)
            path.write_text(text, encoding='utf-8')
            self.assertEqual(licences.report()['parts'], [
                dict(name='A', version='-', licence='Apache-2.0 OR MIT', source='-'), dict(name='b', version='1', licence='MIT', source='https://b')])
            self.assertIn('A remark.', licences.text())


class Notices(unittest.TestCase):
    def test_each_licence_of_the_lists_is_a_part_with_its_own_owners(self):
        # The phone finds the texts of a part by its name, so two parts with one name would show each other's.
        parts = {part.name: part.texts[0] for part in notices._lists()}
        self.assertEqual(sorted(parts), ['Lists of servers and networks (BSD-3-Clause)', 'Lists of servers and networks (MIT)'])
        self.assertIn('openlibrecommunity', parts['Lists of servers and networks (BSD-3-Clause)'])
        self.assertNotIn('openlibrecommunity', parts['Lists of servers and networks (MIT)'])

    def test_a_release_of_the_phone_may_pack_the_lists_that_its_script_chooses(self):
        # release/seeds.py takes lists under the GPL too. They fit into the app and not into the programs for a computer.
        with mock.patch.object(sys, 'path', [str(ROOT / 'native/android-vpn/release'), *sys.path]):
            import seeds
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'seeds.json'
            path.write_text(json.dumps(dict(sources=[dict(id=name, homepage=f'https://github.com/a/{name}', licence=licence, copyright=(
                seeds.OWNERS.get(name, ''))) for name, licence in seeds.LICENCES.items()])), encoding='utf-8')
            parts = notices._lists(path)
        notices.check(parts, 'gpl')
        gpl, = (part for part in parts if part.name == 'Lists of servers and networks (GPL-3.0)')
        self.assertIn('https://github.com/a/v2go', gpl.texts[0])
        self.assertIn('GNU GENERAL PUBLIC LICENSE', gpl.texts[1])
        with self.assertRaisesRegex(notices.LicenceError, 'GPL-3.0'):
            notices.check(parts, 'desktop')

    def test_the_words_of_a_licence_are_known(self):
        for name, found in (('Apache-2.0', {'Apache-2.0'}), ('LGPL-3.0', {'LGPL-3.0-only'}), ('LGPL-2.1', {'LGPL-2.1-or-later'}),
                            ('GPL-3.0', {'GPL-3.0-only'}), ('libffi', {'MIT'}), ('zstd', {'BSD-3-Clause'}), ('mpdecimal', {'BSD-2-Clause'}),
                            ('xz', {'0BSD'})):
            with self.subTest(text=name):
                self.assertEqual(notices.identify(notices._text(name)), found)
        self.assertEqual(notices.identify(licences.own_text()), {'AGPL-3.0'})
        self.assertEqual(notices.identify('Business Source License 1.1'), {'BUSL-1.1'})
        self.assertEqual(notices.identify('All rights reserved.'), set())

    def test_an_expression_needs_a_side_that_fits(self):
        free = notices.ALLOWED['desktop']
        for text in ('MIT', 'MIT OR GPL-2.0-only', '(MIT OR Apache-2.0) AND Unicode-3.0', 'Apache-2.0 WITH LLVM-exception'):
            self.assertTrue(notices.fits(text, free), text)
        for text in ('', 'GPL-3.0-only', 'MIT AND GPL-3.0-only', 'AND', 'MIT MIT', 'BUSL-1.1', '__import__("os")'):
            self.assertFalse(notices.fits(text, free), text)
        self.assertTrue(notices.fits('MIT AND GPL-3.0-only', notices.ALLOWED['gpl']))
        self.assertFalse(notices.fits('BUSL-1.1', notices.ALLOWED['gpl']))

    def test_a_part_without_a_licence_or_without_its_text_stops(self):
        good = notices.Part('good', '1', 'MIT', '', ['text'])
        notices.check([good], 'desktop')
        for bad in (notices.Part('bad', '1', '', '', ['text']), notices.Part('bad', '1', 'GPL-3.0-only', '', ['text']),
                    notices.Part('bad', '1', 'MIT', '')):
            with self.assertRaisesRegex(notices.LicenceError, 'bad 1'):
                notices.check([good, bad], 'desktop')

    def test_a_file_of_nobody_stops_and_our_own_does_not(self):
        with tempfile.TemporaryDirectory() as folder:
            strange = Path(folder) / 'libstrange.so.1'
            strange.touch()
            own = [('proxy_workbench', str(ROOT / 'proxy_workbench/__init__.py'), 'PYMODULE')]
            names = {part.name for part in notices.python_parts(own)}
            self.assertEqual(names, {'Python'})
            with self.assertRaisesRegex(notices.LicenceError, 'libstrange'):
                notices.python_parts([*own, ('libstrange.so.1', str(strange), 'BINARY')])

    def test_a_module_of_openssl_is_known_by_its_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            files = [Path(folder) / place / 'legacy.dylib' for place in ('ossl-modules', 'elsewhere')]
            for file in files:
                file.parent.mkdir()
                file.touch()
            known, strange = [(f'{file.parent.name}/legacy.dylib', str(file), 'BINARY') for file in files]
            part = next(part for part in notices.python_parts([known]) if part.name == 'OpenSSL')
            self.assertEqual(part.licence, 'Apache-2.0')
            with self.assertRaisesRegex(notices.LicenceError, 'elsewhere'):
                notices.python_parts([strange])

    def test_libraries_of_the_system_are_known_and_readline_is_refused(self):
        for file, name in {'libssl.so.3': 'OpenSSL', 'libcrypto-3.dll': 'OpenSSL', 'sqlite3.dll': 'SQLite', 'libffi-8.dll': 'libffi',
                           'libz.so.1': 'zlib', 'libuuid.so.1': 'libuuid', 'libgcc_s.so.1': 'GCC run-time libraries',
                           'VCRUNTIME140_1.dll': 'Microsoft Visual C++ Runtime', 'python313.dll': '', 'libpython3.12.so.1.0': ''}.items():
            self.assertEqual(notices._system(file)[1], name, file)
        self.assertIsNone(notices._system('libstrange.so.1'))
        for file in ('libreadline.so.8', 'libgdbm.so.6'):
            with self.assertRaisesRegex(notices.LicenceError, 'GPL'):
                notices._system(file)
        for row in notices.SYSTEM:
            for text in (row[4] or '').split():
                self.assertTrue(notices._text(text).strip(), text)

    def test_the_installed_libraries_all_have_a_licence_and_a_text(self):
        from importlib import metadata
        for name in ('httpx', 'httpcore', 'h11', 'anyio', 'idna', 'certifi', 'socksio', 'keyring', 'tzdata', 'cryptography', 'cffi'):
            with self.subTest(package=name):
                notices.check([notices._package(metadata.distribution(name))], 'desktop')
        self.assertIn('openssl', notices._package(metadata.distribution('cryptography')).note)

    def test_the_program_names_its_go_libraries(self):
        text = b'\0path\tx\nmod\tworkbench.local/x\t(devel)\t\ndep\tgithub.com/a/b\tv1.0.0\th1:x=\ndep\tgithub.com/c/d\tv1.0.0\n=>\tgithub.com/e/d\tv2.0.0\th1:y=\n'
        self.assertEqual(notices.go_modules(text), {'workbench.local/x': '(devel)', 'github.com/a/b': 'v1.0.0', 'github.com/e/d': 'v2.0.0'})
        with self.assertRaises(notices.LicenceError):
            notices.go_modules(b'nothing')
        self.assertEqual(notices._go_source('github.com/vmihailenco/msgpack/v5'), 'https://github.com/vmihailenco/msgpack')

    def test_the_parts_of_mihomo_belong_to_the_pinned_version(self):
        text = notices._core_text()                             # It refuses the text of another version.
        rows = licences.parts(text)
        self.assertGreater(len(rows), 100)
        for row in rows:
            self.assertTrue(notices.fits(row['licence'], notices.ALLOWED['gpl']), row)

    def test_readline_stays_out_of_every_build(self):
        for spec in (ROOT / 'packaging').glob('*.spec'):
            text = spec.read_text(encoding='utf-8')
            self.assertRegex(text, r"excludes=\[\*package_files(?:\.UNUSED|\['UNUSED'\])", spec.name)
            self.assertRegex(text, r"analysis\.datas \+= package_files(?:\.notices|\['notices'\])\(analysis\)", spec.name)

    def test_the_pinned_sources_of_a_release_have_the_texts(self):
        with mock.patch.object(sys, 'path', [str(ROOT / 'packaging'), *sys.path]):
            import build_asset_wheel
        wanted = {'packaging/notices.py', *(path.relative_to(ROOT).as_posix() for path in notices.TEXTS.iterdir())}
        self.assertLessEqual(wanted, build_asset_wheel.DESKTOP_FILES)


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Page(unittest.TestCase):
    route, until = internet.Desktop.route, internet.Desktop.until

    def setUp(self):
        self.enterContext(folded())
        internet.Desktop.setUp(self)

    def test_the_page_opens_from_the_help_and_shows_the_parts(self):
        text = notices.render('Title', 'Lead', [notices.Part(name, '1.0', 'MIT', f'https://example.org/{name}', ['text']) for name in (
            'anyio', 'certifi', 'cryptography')])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / licences.NAME
            path.write_text(text, encoding='utf-8')
            with mock.patch.object(licences, 'notices_file', return_value=path):
                for language, title in (('en', 'Licenses'), ('ru', 'Лицензии')):
                    for width, height in ((1280, 860), (390, 800)):
                        with self.subTest(language=language, width=width):
                            self.page.set_viewport_size(dict(width=width, height=height))
                            self.page.goto('about:blank')
                            self.page.goto(self.url + '#help', timeout=30000)
                            self.page.evaluate('code => setLang(code)', language)
                            self.page.locator('#licences-card [data-licences]').click()
                            self.until("document.querySelectorAll('#licences-parts tr').length === 3")
                            self.assertEqual(self.page.locator('#licences-title').inner_text(), title)
                            seen = self.page.locator('#licences').inner_text()
                            self.assertIn('GPL-3.0', seen)
                            self.assertNotIn('workspace.licences', seen)
                            self.assertFalse(re.search(r'\{\w+\}', seen), seen)
                            self.assertFalse(self.page.evaluate("(() => { const box = document.getElementById('licences'); return box.scrollWidth > box.clientWidth + 1; })()"))
                            if shots := os.environ.get('PWB_LICENCES_SHOTS'):
                                self.page.screenshot(path=str(Path(shots) / f'licences-{language}-{width}.png'))
                            self.page.keyboard.press('Escape')
                            self.until("!document.getElementById('licences').open")
                answer = self.page.request.get(self.url.split('#')[0].rstrip('/') + '/licences.txt')
                self.assertIn('text/plain', answer.headers['content-type'])
                self.assertIn('GNU AFFERO GENERAL PUBLIC LICENSE', answer.text())


if __name__ == '__main__':
    unittest.main()
