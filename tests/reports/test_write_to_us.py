"""Tests for the 'It did not work? Write to us' report, shared contacts and error sentences."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.base import branding, diagnostics
from proxy_workbench.reports import issue_report
from proxy_workbench.unblock.diagnosis import diagnose, field_report
from proxy_workbench.unblock.service import check as service_check
from tests.support import web_support as ws


ROOT = Path(__file__).resolve().parents[2]
PRIVATE_IP4 = '203.0.113.42'
PRIVATE_IP6 = '2001:db8::dead:beef'
PRIVATE_URL = 'https://secret.example.org/path?token=abcdef123456'
PRIVATE_VLESS = 'vless://11111111-2222-3333-4444-555555555555@node.example.org:443?security=reality#my-server'
PRIVATE_KEY = 'sk-secretkeyvalue1234567890'
PRIVATE_PATH = '/Users/alice/private/config.json'
PRIVATE_EMAIL = 'alice@example.org'


def _unblock_group_codes():
    text = (ROOT / 'proxy_workbench' / 'ui' / 'unblock.js').read_text(encoding='utf-8')
    block = re.search(r'const groups = \{(.+?)\n  \};', text, re.S)
    assert block, 'unblock.js groups block not found'
    found = set()
    for _, raw in re.findall(r'([a-zA-Z0-9_]+):\s*((?:"[^"]*"|\'[^\']*\'|\s|\+)+)', block.group(1)):
        for part in re.findall(r'[\'"]([^\'"]+)[\'"]', raw):
            found.update(part.split())
    return found


class ContactsParityTests(unittest.TestCase):
    def test_contacts_match_everywhere(self):
        path = ROOT / 'frontend' / 'contacts.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(set(data), {'mail', 'telegram', 'telegram_handle', 'github_discussions'})
        self.assertEqual(branding.contacts(), data)
        self.assertEqual(branding.MAIL_ADDRESS, data['mail'])
        self.assertEqual(branding.TELEGRAM_URL, data['telegram'])
        self.assertEqual(branding.TELEGRAM_HANDLE, data['telegram_handle'])
        self.assertEqual(branding.DISCUSSIONS_URL, data['github_discussions'])

        # No package of the program can lose them: they are lines of its code. The phone and the website get the file.
        self.assertFalse((ROOT / 'proxy_workbench' / 'data' / 'contacts.json').exists())
        self.assertIn('"../../frontend/contacts.json", "assets/contacts.json"', (ROOT / 'native' / 'android-vpn' / 'build.sh').read_text(encoding='utf-8'))
        site_contacts = ROOT / 'docs' / '_data' / 'contacts.json'
        self.assertEqual(site_contacts.read_text(encoding='utf-8'), path.read_text(encoding='utf-8'))

        # Injected into Desktop bundle app.js.
        app_js = (ROOT / 'proxy_workbench' / 'ui' / 'app.js').read_text(encoding='utf-8')
        match = re.search(r'const PROJECT_CONTACTS = Object\.freeze\((\{[^}]+\})\);', app_js)
        self.assertIsNotNone(match)
        self.assertEqual(json.loads(match.group(1)), data)

        # Android Project.java constants match.
        project_java = (ROOT / 'native' / 'android-vpn' / 'src' / 'state' / 'Project.java').read_text(encoding='utf-8')
        self.assertIn(f'TELEGRAM = "{data["telegram"]}"', project_java)
        self.assertIn(f'TELEGRAM_HANDLE = "{data["telegram_handle"]}"', project_java)
        self.assertIn('DISCUSSIONS = PAGE + "/discussions"', project_java)
        self.assertEqual(data['github_discussions'], branding.PROJECT_URL + '/discussions')

        # Website config, layouts and terms pages match.
        config = (ROOT / 'docs' / '_config.yml').read_text(encoding='utf-8')
        self.assertIn(f'telegram_url: "{data["telegram"]}"', config)
        for layout_name in ('_layouts/doc.html', '_includes/footer.html'):
            self.assertIn('site.data.contacts.mail', (ROOT / 'docs' / layout_name).read_text(encoding='utf-8'), layout_name)
        for terms in ('terms.md', 'terms.ru.md'):
            text = (ROOT / 'docs' / terms).read_text(encoding='utf-8')
            self.assertIn(data['telegram'], text, terms)
            self.assertIn(data['telegram_handle'], text, terms)

        # English and Russian guides with the support footer include both Telegram and GitHub plus AI.
        en_footer = f'Something does not work? Ask an AI or write to the project on [Telegram]({data["telegram"]}) or [GitHub]({data["github_discussions"]}).'
        ru_footer = f'Не получилось? Спросите ИИ или напишите проекту в [Telegram]({data["telegram"]}) или на [GitHub]({data["github_discussions"]}).'
        en_hits = ru_hits = 0
        for md in (ROOT / 'docs').rglob('*.md'):
            body = md.read_text(encoding='utf-8')
            en_hits += body.count(en_footer)
            ru_hits += body.count(ru_footer)
            self.assertNotIn(f'Something does not work? Ask an AI or [write to the project]({data["github_discussions"]}).', body, md)
            self.assertNotIn(f'Не получилось? Спросите ИИ или [напишите в поддержку проекта]({data["github_discussions"]}).', body, md)
        self.assertGreater(en_hits, 200)
        self.assertGreater(ru_hits, 100)

    def test_only_a_sound_address_gets_into_the_program(self):
        spec = importlib.util.spec_from_file_location('frontend_build_contacts', ROOT / 'frontend' / 'build.py')
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        base = json.loads((ROOT / 'frontend' / 'contacts.json').read_text(encoding='utf-8'))
        program = (ROOT / 'proxy_workbench' / 'base' / 'branding.py').read_text(encoding='utf-8')
        for valid in ('', 'help@proxyworkbench.com', 'a.b+c@sub.example.org'):
            data = build.contacts(json.dumps({**base, 'mail': valid}))
            self.assertIn(f'MAIL_ADDRESS = "{valid}"\n', build.with_contacts(program, data))
        for invalid in ('bad', 'a@b', 'help@proxyworkbench.com?subject=x', 'a b@c.com', 'help@proxyworkbench.c', 'x"@y.com', 123, None):
            with self.subTest(mail=invalid), self.assertRaises(ValueError):
                build.contacts(json.dumps({**base, 'mail': invalid}))


class ReportSanitizationTests(unittest.TestCase):
    def test_no_address_link_key_path_or_site_name_leaks(self):
        fake_auto = SimpleNamespace(
            network=f'wifi-{PRIVATE_IP4}-{PRIVATE_URL}',
            steps=[
                dict(way='own', state='failed', detail=PRIVATE_VLESS),
                dict(way='public', state='trying', server=PRIVATE_IP4),
                dict(way=PRIVATE_URL, state='failed'),
                dict(way='warp', state='waiting'),
                dict(way='tor', state=PRIVATE_KEY),
            ],
        )
        class FakeService:
            def __init__(self):
                self._auto = fake_auto

            def limits(self):
                return True

            def recent(self):
                return SimpleNamespace(code='sni_blocked', target=PRIVATE_URL, detail=PRIVATE_IP6)

            def tries(self):
                return [
                    field_report.Attempt('reality_tcp', 0, 1, target=PRIVATE_VLESS),
                    field_report.Attempt(PRIVATE_KEY, 1, 1, target=PRIVATE_EMAIL),
                ]

        fake_service = FakeService()
        fake_desk = SimpleNamespace(
            line=dict(
                speed=dict(state='done', good='slow', down=0.5),
                address=dict(state='done', verdict='listed', address=PRIVATE_IP4, provider='Secret ISP', country='XX'),
                leaks=dict(state='done', verdict='leak', resolvers=[PRIVATE_IP6, 'dns.example.org']),
            ),
        )
        fake_app = SimpleNamespace(_unblock=fake_service, _diagnostic_report=mock.Mock(return_value=({}, {}, [], None, None, [])))
        with mock.patch.dict(service_check._desks, {fake_service: fake_desk}):
            reply = issue_report.problem(fake_app, 'check', ['no_working_nodes', 'sni_blocked'], pressed='check', lang='en')
        text = reply['text']
        self.assertIn('Pressed: Connection check', text)
        self.assertIn('Network: approved sites only, sni_blocked', text)
        self.assertIn('Tried: own (failed), public (trying), reality_tcp (fails)', text)
        self.assertIn('Check: speed=slow, address=listed, leaks=leak', text)
        self.assertNotIn('warp (waiting)', text)
        for forbidden in (PRIVATE_IP4, PRIVATE_IP6, PRIVATE_URL, PRIVATE_VLESS, PRIVATE_KEY, PRIVATE_PATH,
                          PRIVATE_EMAIL, 'example.org', 'Secret ISP', 'dns.example.org', 'wifi-'):
            self.assertNotIn(forbidden, text)
        self.assertEqual(reply['contacts'], branding.contacts())

    def test_sanitize_line_scrubs_raw_inputs(self):
        dirty = f'err {PRIVATE_IP4} {PRIVATE_IP6} {PRIVATE_URL} {PRIVATE_VLESS} {PRIVATE_KEY} {PRIVATE_PATH} {PRIVATE_EMAIL}'
        clean = issue_report._sanitize_line(dirty)
        for forbidden in (PRIVATE_IP4, PRIVATE_IP6, 'secret.example.org', 'node.example.org',
                          PRIVATE_KEY, '/Users/alice', 'alice@example.org'):
            self.assertNotIn(forbidden, clean)

    def test_pressed_validation(self):
        fake_app = SimpleNamespace()
        with self.assertRaises(ValueError):
            issue_report.problem(fake_app, 'main', ['timeout'], pressed='evil')

    def test_subject_names_short_os(self):
        fake_app = SimpleNamespace()
        for plat, expected in (
            ('win32', f'Proxy Workbench {branding.PRODUCT_VERSION}, Windows'),
            ('darwin', f'Proxy Workbench {branding.PRODUCT_VERSION}, macOS'),
            ('linux', f'Proxy Workbench {branding.PRODUCT_VERSION}, Linux'),
            ('sunos5', f'Proxy Workbench {branding.PRODUCT_VERSION}'),
        ):
            with self.subTest(platform=plat), mock.patch.object(issue_report.sys, 'platform', plat):
                reply = issue_report.problem(fake_app, 'main', ['timeout'])
                self.assertEqual(reply['subject'], expected)


class ErrorSentenceCoverageTests(unittest.TestCase):
    def test_every_error_code_has_plain_en_and_ru_sentences(self):
        codes = set(diagnostics.CODES) | set(diagnose.CODES) | set(issue_report._REASONS) | _unblock_group_codes() | set(issue_report._EXTRA_CODES)
        self.assertGreater(len(codes), 550)
        for lang in ('en', 'ru'):
            fallback = issue_report.explain_code('__unknown_code_sentinel__', lang)
            self.assertTrue(fallback)
            for code in sorted(codes):
                with self.subTest(lang=lang, code=code):
                    sentence = issue_report.explain_code(code, lang)
                    self.assertTrue(sentence.strip(), f'Empty sentence for {code} ({lang})')
                    self.assertNotIn('—', sentence, f'Em dash in sentence for {code} ({lang})')
                    if code != 'unknown_error':
                        self.assertNotEqual(sentence, fallback, f'Missing sentence for {code} ({lang})')

    def test_explain_code_in_packaged_tree_only(self):
        files = runpy.run_path(str(ROOT / 'packaging' / 'package_files.py'))['files']()
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            for rel, src in files.items():
                dst = tree / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            self.assertFalse((tree / 'frontend').exists())
            script = (
                "from pathlib import Path\n"
                "import sys\n"
                "tree, root = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()\n"
                "sys.path = [str(tree)] + [p for p in sys.path if p and Path(p).resolve() != root]\n"
                "from proxy_workbench.reports import issue_report\n"
                "assert Path(issue_report.__file__).resolve().is_relative_to(tree), issue_report.__file__\n"
                "codes = issue_report._unblock_code_map()\n"
                "assert len(codes) > 500, len(codes)\n"
                "for key in ('other_vpn', 'no_working_node', 'auth', 'pac_in_use', 'disk_full'):\n"
                "    assert key in codes, key\n"
                "for lang in ('en', 'ru'):\n"
                "    fallback = issue_report.explain_code('__unknown_code_sentinel__', lang)\n"
                "    for code in sorted(codes):\n"
                "        sentence = issue_report.explain_code(code, lang)\n"
                "        assert sentence.strip(), (lang, code)\n"
                "        assert '\\u2014' not in sentence, (lang, code, sentence)\n"
                "        if code != 'unknown_error':\n"
                "            assert sentence != fallback, (lang, code, sentence)\n"
            )
            subprocess.run([sys.executable, '-c', script, str(tree), str(ROOT)],
                           cwd=tree, capture_output=True, text=True, check=True, timeout=60)


class DesktopMarkupTests(unittest.TestCase):
    def test_write_to_us_elements_exist_in_built_ui(self):
        html = (ROOT / 'proxy_workbench' / 'ui' / 'index.html').read_text(encoding='utf-8')
        app_js = (ROOT / 'proxy_workbench' / 'ui' / 'app.js').read_text(encoding='utf-8')
        for ident in ('ob-problem', 'ob-check-write', 'help-write-us', 'gh-problem-note',
                      'gh-problem-mail', 'gh-problem-telegram', 'gh-problem-form', 'gh-problem-copy', 'gh-problem-status'):
            self.assertIn(f'id="{ident}"', html, ident)
        mail_pos = html.index('id="gh-problem-mail"')
        tg_pos = html.index('id="gh-problem-telegram"')
        self.assertLess(mail_pos, tg_pos)
        mail_tag = html[html.rfind('<a', 0, mail_pos):html.index('</a>', mail_pos) + 4]
        self.assertIn(' hidden', mail_tag)
        self.assertNotIn('target="_blank"', mail_tag)
        self.assertIn('shell-row-write', app_js)
        self.assertNotIn('?text=', app_js)

    def test_mail_translations_in_all_twelve_desktop_languages(self):
        catalogs = runpy.run_path(str(ROOT / 'packaging' / 'locale_coverage.py'))['catalogs'](ROOT / 'proxy_workbench' / 'ui')
        expected = {'en', 'ru', 'de', 'es', 'fr', 'it', 'ja', 'pl', 'pt', 'tr', 'uk', 'zh'}
        self.assertTrue(expected.issubset(catalogs))
        for code in sorted(expected):
            words = catalogs[code][0]
            with self.subTest(lang=code):
                self.assertTrue(words.get('workspace.github.writeMail', '').strip())
                copied = words.get('workspace.github.mailCopied', '').strip()
                self.assertTrue(copied)
                self.assertIn('{mail}', copied)

    @unittest.skipUnless(shutil.which('node'), 'node is required')
    def test_mailto_builder_and_valid_contacts(self):
        source = (ROOT / 'frontend' / 'app' / 'github.js').read_text(encoding='utf-8')
        start = source.index('const MAIL_RE = ')
        end = source.index('function fallbackMailSubject()')
        snippet = source[start:end]
        ws.node_ok(
            "const assert = require('node:assert/strict');\n"
            "const PROJECT_CONTACTS = {mail: 'fallback@proxyworkbench.com', telegram: 'https://t.me/david1799', "
            "github_discussions: 'https://github.com/DavidVoitenko/proxy-workbench/discussions'};\n"
            "const projectWords = key => ({mailShortened: 'сокращено'})[key];\n"
            + snippet + r"""
assert.equal(validContacts(null).mail, 'fallback@proxyworkbench.com');
assert.equal(validContacts({mail: ''}).mail, '');
assert.equal(validContacts({mail: 'help@proxyworkbench.com'}).mail, 'help@proxyworkbench.com');
assert.equal(validContacts({mail: 'bad?subject=1'}).mail, '');
assert.equal(validContacts({mail: 42}).mail, '');

const shortLink = buildMailto('help@proxyworkbench.com', 'Proxy Workbench 4.1.1, Windows', 'Привет\nмир 😀', 'Line 1\r\nLine 2\nLine 3');
assert.ok(shortLink.startsWith('mailto:help@proxyworkbench.com?subject=Proxy%20Workbench%204.1.1%2C%20Windows&body='));
assert.ok(!shortLink.includes('+'));
assert.ok(shortLink.includes('%0D%0A'));
const bodyPart = shortLink.split('&body=')[1];
assert.ok(!/%0A(?!)|(?<!%0D)%0A|%0D(?!%0A)/.test(bodyPart));
assert.equal(decodeURIComponent(bodyPart), 'Привет\r\nмир 😀\r\n\r\nLine 1\r\nLine 2\r\nLine 3');

const longTech = Array.from({length: 120}, (_, i) => `Line ${i}: timeout in module`).join('\n');
const truncated = buildMailto('help@proxyworkbench.com', 'Proxy Workbench 4.1.1, Windows', 'Сайт не открылся', longTech);
assert.ok(truncated.length <= MAILTO_MAX, `length=${truncated.length}`);
const decodedTrunc = decodeURIComponent(truncated.split('&body=')[1]);
assert.ok(decodedTrunc.startsWith('Сайт не открылся\r\n\r\nLine 0:'));
assert.ok(decodedTrunc.endsWith('\r\n... [сокращено]'));

const hugeNote = 'Привет日本語😀 '.repeat(200);
const hugeLink = buildMailto('help@proxyworkbench.com', 'Proxy Workbench 4.1.1, Windows', hugeNote, 'Report');
assert.ok(hugeLink.length <= MAILTO_MAX, `huge length=${hugeLink.length}`);
const decodedHuge = decodeURIComponent(hugeLink.split('&body=')[1]);
assert.ok(decodedHuge.endsWith('[сокращено]'));
assert.ok(!/[\uD800-\uDFFF]/.test(decodedHuge.replace(/[\uD800-\uDBFF][\uDC00-\uDFFF]/g, '')));
"""
        )


if __name__ == '__main__':
    unittest.main()
