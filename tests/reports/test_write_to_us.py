"""Tests for the 'It did not work? Write to us' report, shared contacts and error sentences."""
from __future__ import annotations

import json
from pathlib import Path
import re
from types import SimpleNamespace
import unittest
from unittest import mock

from proxy_workbench.base import branding, diagnostics
from proxy_workbench.reports import issue_report
from proxy_workbench.unblock.diagnosis import diagnose, field_report
from proxy_workbench.unblock.service import check as service_check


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
        path = ROOT / 'proxy_workbench' / 'data' / 'contacts.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        self.assertEqual(set(data), {'telegram', 'telegram_handle', 'github_discussions'})
        self.assertEqual(branding.contacts(), data)
        self.assertEqual(branding.TELEGRAM_URL, data['telegram'])
        self.assertEqual(branding.TELEGRAM_HANDLE, data['telegram_handle'])
        self.assertEqual(branding.DISCUSSIONS_URL, data['github_discussions'])

        # Packaged in Python wheel and Android APK assets.
        self.assertIn('"data/contacts.json"', (ROOT / 'pyproject.toml').read_text(encoding='utf-8'))
        self.assertIn('"data/contacts.json"', (ROOT / 'native' / 'android-vpn' / 'build.sh').read_text(encoding='utf-8'))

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

        # Website config and terms pages match.
        config = (ROOT / 'docs' / '_config.yml').read_text(encoding='utf-8')
        self.assertIn(f'telegram_url: "{data["telegram"]}"', config)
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


class DesktopMarkupTests(unittest.TestCase):
    def test_write_to_us_elements_exist_in_built_ui(self):
        html = (ROOT / 'proxy_workbench' / 'ui' / 'index.html').read_text(encoding='utf-8')
        app_js = (ROOT / 'proxy_workbench' / 'ui' / 'app.js').read_text(encoding='utf-8')
        for ident in ('ob-problem', 'ob-check-write', 'help-write-us', 'gh-problem-note',
                      'gh-problem-telegram', 'gh-problem-form', 'gh-problem-copy', 'gh-problem-status'):
            self.assertIn(f'id="{ident}"', html, ident)
        self.assertIn('shell-row-write', app_js)
        self.assertNotIn('?text=', app_js)


if __name__ == '__main__':
    unittest.main()
