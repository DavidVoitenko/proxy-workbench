"""Plain-language guidance of vpn_conflicts. Synthetic exports only; nothing reads the live system."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from proxy_workbench.base import i18n
from proxy_workbench.vpn import conflicts as vc
from tests.support.offline_guard import offline_network
from tests.vpn.test_vpn_conflicts import (LINUX_CLEAN, LINUX_CONFLICT, MACOS, PRIVATE, ROUTE_PRINT, codes, envelope,
                                          linux)


SOURCE = Path(vc.__file__).read_text(encoding='utf-8')
ADDRESS = re.compile(r'\b\d{1,3}(?:\.\d{1,3}){3}\b|\b[0-9a-f]{1,4}(?::[0-9a-f]{0,4}){2,}', re.IGNORECASE)
# Guidance must never suggest evading blocks or switching off protection.
FORBIDDEN = ('обход', 'обойти', 'bypass', 'circumvent', 'dpi', 'censorship', 'firewall', 'брандмауэр',
             'disable the', 'выключите защиту', 'turn off protection', '/users/', 'c:\\users')
REPORT_KEYS = {'version', 'verdict', 'complete', 'os', 'format', 'counts', 'adapter_names_used', 'ports_checked',
               'findings'}
FINDING_KEYS = {'code', 'basis', 'severity', 'count', 'summary', 'advice'}
OS_PREFIX = {'linux': 'Linux', 'macos': 'macOS', 'windows': 'Windows'}

PROXY_CONFLICT = dict(
    format='records',
    entries=[dict(kind='http', enabled=True, host='proxy.invalid', port=3128),
             dict(kind='socks', enabled=True, host='127.0.0.1', port=1080),
             dict(kind='https', enabled=True, host='localhost', port=8765),
             dict(kind='pac', enabled=True)])
PORT_PLAN = dict(full_tunnel=True, ipv6='leave', prefixes=['10.66.0.0/24', '192.0.2.0/25'],
                 ports=dict(port=8899, api_port=8765, gateway_port=8899))


def emitted_codes():
    """Every finding code that the analysis source can emit."""
    found = set()
    for code in re.findall(r"_finding\(f?'([a-z0-9_{}]+)'", SOURCE):
        if code.startswith('ipv{family}_'):
            found.update(code.replace('{family}', str(family)) for family in (4, 6))
        else:
            found.add(code)
    for code in re.findall(r"\('(system_proxy_[a-z_]+)', '(?:evidence|assumption)'", SOURCE):
        found.add(code)
    return found


def texts(value):
    if isinstance(value, dict):
        for item in value.values():
            yield from texts(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from texts(item)
    elif isinstance(value, str):
        yield value


class ConflictGuidance(unittest.TestCase):
    def setUp(self):
        guard = self.enterContext(offline_network())
        self.addCleanup(self.assertEqual, guard, [])
        self.addCleanup(guard.collect_children)
        self.enterContext(patch.object(i18n, 'LANG', 'en'))
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def assertPrivate(self, shown):
        for private in (*PRIVATE, str(self.tmp)):
            self.assertNotIn(private, shown)

    def assertExplained(self, text, report, lang):
        """Each finding shows its constant title, cause and steps in ``lang``; the code is a reference."""
        self.assertPrivate(text)
        for finding in report['findings']:
            info = vc.guidance(finding['code'], lang, report['os'])
            self.assertIsNotNone(info, finding['code'])
            self.assertIn(f"{info['category_title']}: {info['title']}", text)
            self.assertIn(info['cause'], text)
            for step in info['steps']:
                self.assertIn(step, text)
            self.assertIn(finding['code'], text)

    # ------------------------------------------------------------ catalog

    def test_every_emitted_code_and_reason_has_guidance(self):
        emitted = emitted_codes()
        self.assertGreater(len(emitted), 30)
        self.assertEqual(emitted - set(vc.FINDING_CODES), set())
        reasons = set(re.findall(r"ExportError\('([a-z_]+)'", SOURCE)) | {'unsafe_path'}
        self.assertEqual(reasons - set(vc.REASON_CODES), set())
        catalog = vc.guidance_catalog()
        self.assertEqual(set(catalog['findings']), set(vc.FINDING_CODES))
        self.assertEqual(set(catalog['reasons']), {*vc.REASON_CODES, 'unknown'})

    def test_catalog_is_constant_bilingual_and_safe(self):
        catalog = vc.guidance_catalog()
        with patch.object(i18n, 'LANG', 'ru'):
            self.assertEqual(vc.guidance_catalog(), catalog)
        self.assertEqual(json.loads(json.dumps(catalog, ensure_ascii=False)), catalog)
        self.assertEqual(catalog['languages'], ['ru', 'en'])
        ids = [category['id'] for category in catalog['categories']]
        self.assertEqual(ids, list(vc.CATEGORIES))
        self.assertEqual(len(ids), len(set(ids)))
        self.assertLessEqual(len(ids), 10)
        used = {entry['category'] for group in ('findings', 'reasons') for entry in catalog[group].values()}
        self.assertEqual(used, set(vc.CATEGORIES))
        for group in ('findings', 'reasons'):
            for code, entry in catalog[group].items():
                with self.subTest(code=code):
                    self.assertIn(entry['category'], vc.CATEGORIES)
                    self.assertIn(entry['os_hint'], (None, *vc.OS_HINTS))
                    for lang in ('ru', 'en'):
                        self.assertTrue(entry[lang]['title'] and entry[lang]['cause'] and entry[lang]['steps'])
                        self.assertNotIn('{', entry[lang]['title'] + entry[lang]['cause'])
                    self.assertRegex(entry['ru']['title'] + entry['ru']['cause'], '[а-яё]')
                    self.assertNotEqual(entry['ru']['cause'], entry['en']['cause'])
                    self.assertEqual(len(entry['ru']['steps']), len(entry['en']['steps']))
        for text in texts(catalog):
            self.assertIsNone(ADDRESS.search(text), text)
            self.assertPrivate(text)
            for word in FORBIDDEN:
                self.assertNotIn(word, text.lower())
        for family in (4, 6):
            self.assertIn(f'IPv{family}', catalog['findings'][f'ipv{family}_split_default']['en']['title'])

    def test_guidance_lookup_and_os_hints(self):
        self.assertIsNone(vc.guidance('not_a_code'))
        self.assertIsNone(vc.guidance(None))
        plain = vc.guidance('ipv4_tunnel_like_capture', 'en')
        self.assertEqual(plain['category'], 'other_vpn')
        for os_name, prefix in OS_PREFIX.items():
            with self.subTest(os=os_name):
                hinted = vc.guidance('ipv4_tunnel_like_capture', 'en', os_name)
                self.assertEqual(hinted['steps'][:-1], plain['steps'])
                self.assertTrue(hinted['steps'][-1].startswith(prefix + ':'))
                proxy = vc.guidance('system_proxy_remote', 'ru', os_name)
                self.assertTrue(proxy['steps'][-1].startswith(prefix))
        self.assertEqual(vc.guidance('ipv4_policy_table_default', 'en', 'windows')['steps'],
                         vc.guidance('ipv4_policy_table_default', 'en')['steps'])
        with patch.object(i18n, 'LANG', 'ru'):
            self.assertEqual(vc.guidance('local_port_duplicate')['category_title'], 'Локальные порты')
        unknown = vc.reason_guidance('something_new', 'en')
        self.assertEqual((unknown['category'], unknown['title']), ('input', 'The file was not accepted'))

    # ------------------------------------------------- real entry points

    def test_route_exports_of_three_systems_are_explained_in_both_languages(self):
        for raw, os_name, expected in ((LINUX_CONFLICT, 'linux', 'ipv4_split_default'),
                                       (MACOS, 'macos', 'ipv4_tunnel_like_capture'),
                                       (ROUTE_PRINT, 'windows', 'ipv4_multiple_defaults')):
            report = vc.analyze_bytes(raw.encode('utf-8'))
            self.assertEqual(report['os'], os_name)
            self.assertIn(expected, codes(report))
            self.assertEqual(set(report), REPORT_KEYS)
            for finding in report['findings']:
                self.assertEqual(set(finding), FINDING_KEYS)
            for lang in ('ru', 'en'):
                with self.subTest(os=os_name, lang=lang):
                    text = vc.render(report, lang)
                    self.assertExplained(text, report, lang)
                    self.assertIn(OS_PREFIX[os_name] + ':', text)
                    self.assertIn(f"({report['verdict']})", text)
            # The report was produced in English; Russian text must not carry English observations.
            russian = vc.render(report, 'ru')
            for finding in report['findings']:
                self.assertNotIn(finding['summary'], russian)

    def test_tunnel_port_and_proxy_conflicts_from_an_envelope(self):
        document = envelope(linux(LINUX_CONFLICT), interfaces={'eth-private': 'tunnel'},
                            system_proxy=PROXY_CONFLICT, plan=PORT_PLAN)
        report = vc.analyze(document)
        self.assertEqual(report['verdict'], 'conflict_signal')
        found = codes(report)
        expected = {'ipv4_declared_tunnel_capture': 'other_vpn', 'ipv4_planned_prefix_overlap': 'address_overlap',
                    'ipv6_bypass_planned': 'ipv6', 'local_port_duplicate': 'local_ports',
                    'system_proxy_remote': 'system_proxy', 'system_proxy_local_other': 'system_proxy',
                    'system_proxy_port_clash': 'system_proxy', 'system_proxy_auto': 'system_proxy'}
        for code, category in expected.items():
            self.assertIn(code, found)
            self.assertEqual(vc.guidance(code)['category'], category)
        for lang in ('ru', 'en'):
            text = vc.render(report, lang)
            self.assertExplained(text, report, lang)
        english = vc.render(report, 'en')
        self.assertIn('Areas: Another VPN or tunnel', english)
        self.assertIn('[conflict][evidence]', english)
        self.assertIn('Code for support: local_port_duplicate', english)
        russian = vc.render(report, 'ru')
        self.assertIn('[конфликт][признак]', russian)
        self.assertIn('Рабочий или корпоративный VPN не отключайте без согласия администратора.', russian)

    def test_invalid_input_explains_reason_without_echoing_the_line(self):
        cases = ((b'default via 192.0.2.1 dev lan-private metric secret-value\n', 'invalid_metric'),
                 (b'{"version": 1, "os": "linux", "hostname": "secret-value"}', 'invalid_document'),
                 (b'\x00secret-value', 'invalid_encoding'))
        for raw, reason in cases:
            report = vc.analyze_bytes(raw)
            self.assertEqual(report['reason'], reason)
            self.assertEqual(set(report), {'version', 'verdict', 'reason', 'line'})
            for lang in ('ru', 'en'):
                with self.subTest(reason=reason, lang=lang):
                    text = vc.render(report, lang)
                    self.assertPrivate(text)
                    info = vc.reason_guidance(reason, lang)
                    self.assertIn(info['title'], text)
                    self.assertIn(info['cause'], text)
                    for step in info['steps']:
                        self.assertIn(step, text)
        text = vc.render(vc.analyze_bytes(cases[0][0]), 'en')
        self.assertIn('Line: 1.', text)
        for prefix in OS_PREFIX.values():
            self.assertIn(f'  - {prefix}: ', text)
        fallback = vc.render(dict(version=1, verdict='invalid_input', reason='future_reason', line=None), 'ru')
        self.assertIn('Файл не принят', fallback)

    def test_unknown_finding_falls_back_to_report_texts(self):
        report = vc.analyze_bytes(LINUX_CLEAN.encode())
        report['findings'] = [dict(code='future_code', basis='evidence', severity='warning', count=1,
                                   summary='Future summary.', advice='Future advice.')]
        text = vc.render(report, 'en')
        self.assertIn('Future summary.', text)
        self.assertIn('→ Future advice.', text)
        self.assertIn('Code for support: future_code', text)

    def test_unknown_compact_finding_keeps_code_without_summary_or_advice(self):
        report = vc.analyze_bytes(ROUTE_PRINT.encode())
        report['findings'] = [dict(code='legacy_code', basis='missing', severity='info', count=None)]
        for lang, action in (('ru', 'Повторите проверку'), ('en', 'Repeat the check')):
            text = vc.render(report, lang)
            self.assertIn('legacy_code', text)
            self.assertIn(action, text)
            self.assertPrivate(text)

    # ---------------------------------------------------------------- CLI

    def cli(self, *arguments, lang='en'):
        env = dict(os.environ, PROXY_WORKBENCH_LANG=lang)
        run = subprocess.run([sys.executable, '-B', '-m', 'proxy_workbench.vpn_conflicts', *arguments],
                             capture_output=True, timeout=20, env=env,
                             cwd=Path(__file__).resolve().parents[2])
        text = run.stdout.decode('utf-8')
        self.assertPrivate(text + run.stderr.decode('utf-8', 'replace'))
        return run.returncode, text, run.stderr

    def test_cli_language_guidance_catalog_and_unchanged_json(self):
        export = self.tmp / 'export-private.txt'
        export.write_text(LINUX_CONFLICT, encoding='utf-8')
        code, text, err = self.cli(str(export), '--lang', 'ru')
        self.assertEqual((code, err), (vc.EXIT_CODES['conflict_signal'], b''))
        self.assertIn('Что сделать', text)
        self.assertIn('Linux: активные подключения', text)
        self.assertNotIn('What to do', text)
        code, text, err = self.cli(str(export), lang='ru')
        self.assertIn('Почему это важно', text)
        code, text, err = self.cli(str(export), '--json', '--lang', 'ru')
        self.assertEqual((code, err), (vc.EXIT_CODES['conflict_signal'], b''))
        self.assertEqual(json.loads(text), vc.analyze_bytes(LINUX_CONFLICT.encode()))
        code, text, err = self.cli('--guidance')
        self.assertEqual((code, err), (0, b''))
        self.assertEqual(json.loads(text), vc.guidance_catalog())
        code, text, err = self.cli('--guidance', str(export))
        self.assertEqual((code, text), (2, ''))
        code, text, err = self.cli()
        self.assertEqual((code, text), (2, ''))
        code, text, err = self.cli(str(self.tmp / 'missing-export-private'), '--lang', 'en')
        self.assertEqual(code, vc.EXIT_CODES['invalid_input'])
        self.assertIn('Reason: File not found.', text)
        self.assertNotIn('missing-export-private', text)


if __name__ == '__main__':
    unittest.main()
