# SPDX-License-Identifier: GPL-3.0-only
"""Static checks for Sealed protection (server -> WARP), server identity verification, texts, wiring, and docs."""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
PHONE = ROOT / 'native/android-vpn'

ONE_COUNTRY = re.compile(
    r'госуслуг|держпослуг|\bросси|\bрф\b|\bсбер|яндекс|мтс\b|мегафон|билайн|теле2|rustore|вконтакте|russia|\biran|иран|china\b|китай|türkiye|turkey',
    re.I,
)
KEY_WORD = re.compile(r'(?iu)\bkeys?\b|(?<![а-яіїє])ключ(?!ен|а?ть|и(?:те|ть|л))')
NOT_TESTED = re.compile(r'not tested|не тестировал|не проверялся на|не проверено', re.I)
PLACEHOLDER = re.compile(r'%(.)(\$s)?')


def load_xml(folder, filename):
    path = PHONE / 'res' / folder / filename
    rows = ET.parse(path).getroot().findall('string')
    result = {}
    for row in rows:
        name = row.get('name')
        assert name not in result, f'Duplicate {name} in {path}'
        result[name] = row.text or ''
    return result


class SealTexts(unittest.TestCase):
    def setUp(self):
        self.en = load_xml('values', 'seal.xml')
        self.ru = load_xml('values-ru', 'seal.xml')

    def test_identical_keys_and_clean_values(self):
        self.assertEqual(set(self.en), set(self.ru))
        self.assertGreaterEqual(len(self.en), 25)
        for lang, table in (('en', self.en), ('ru', self.ru)):
            for name, text in table.items():
                with self.subTest(lang=lang, name=name):
                    self.assertTrue(name.startswith('seal_'), f'{name} must start with seal_')
                    self.assertTrue(text.strip() and text == text.strip())
                    self.assertNotIn('!', text)
                    self.assertNotIn('\u2014', text)
                    self.assertNotIn('\u2013', text)
                    self.assertNotIn("'", text)
                    self.assertNotIn('"', text)
                    self.assertNotIn('  ', text)
                    self.assertNotRegex(text, ONE_COUNTRY)
                    self.assertNotRegex(text, KEY_WORD)
                    self.assertNotRegex(text, NOT_TESTED)
                    en_ph = []
                    for match in PLACEHOLDER.finditer(self.en[name]):
                        self.assertIsNotNone(match.group(2), f'Unnumbered placeholder in en {name}: {self.en[name]}')
                        en_ph.append(match.group(1))
                    ph = []
                    for match in PLACEHOLDER.finditer(text):
                        self.assertIsNotNone(match.group(2), f'Unnumbered placeholder in {lang} {name}: {text}')
                        ph.append(match.group(1))
                    self.assertEqual(sorted(ph), sorted(en_ph))

    def test_required_exact_labels(self):
        self.assertEqual(self.ru['seal_name'], 'Закрытая')
        self.assertEqual(self.en['seal_name'], 'Sealed')
        self.assertEqual(
            self.ru['seal_hint'],
            'Бесплатный сервер и за ним сеть Cloudflare. Владелец сервера не видит, какие сайты вы открываете, а Cloudflare не видит ваш адрес.',
        )
        self.assertEqual(
            self.en['seal_hint'],
            'A free server and the network of Cloudflare behind it. The owner of the server does not see which sites you open, and Cloudflare does not see your address.',
        )
        self.assertEqual(self.ru['seal_checked_only'], 'Только с проверкой сервера')
        self.assertEqual(self.en['seal_checked_only'], 'Only with a checked identity')

    def test_all_seal_keys_are_referenced_in_src(self):
        java_text = '\n'.join(p.read_text(encoding='utf-8') for p in (PHONE / 'src').rglob('*.java'))
        used = set(re.findall(r'"(seal_[a-z0-9_]+)"', java_text))
        missing = set(self.en) - used
        self.assertEqual(missing, set(), f'Unused seal.xml keys: {sorted(missing)}')


class SealWiring(unittest.TestCase):
    def test_warp_consent_never_auto_ticked(self):
        callers = []
        for path in sorted((PHONE / 'src').rglob('*.java')):
            if 'Warp.accept(' in path.read_text(encoding='utf-8'):
                callers.append(path.name)
        self.assertEqual(callers, ['WarpScreen.java'])

    def test_registration_through_server_flag(self):
        warp_java = (PHONE / 'src/search/Warp.java').read_text(encoding='utf-8')
        warp_go = (PHONE / 'engine/warp.go').read_text(encoding='utf-8')
        self.assertIn('ThroughOnly', warp_java)
        self.assertIn('ThroughOnly', warp_go)
        self.assertIn('registeredDirectly', warp_java)
        self.assertIn('reregisterThrough', warp_java)

    def test_shield_keeps_one_and_two_and_adds_sealed(self):
        shield = (PHONE / 'src/search/Shield.java').read_text(encoding='utf-8')
        self.assertIn('enum Level { ONE, SEALED, TWO }', shield)
        self.assertIn('sealedRoute()', shield)
        self.assertIn('Warp.accepted(', shield)

    def test_checked_only_defaults_false_and_shown_on_safety_and_connection(self):
        safety = (PHONE / 'src/check/Safety.java').read_text(encoding='utf-8')
        self.assertIn('getBoolean(CHECKED_ONLY, false)', safety)
        self.assertIn('seal_id_checked', safety)
        self.assertIn('seal_id_unchecked', safety)
        guard = (PHONE / 'src/ui/Guard.java').read_text(encoding='utf-8')
        self.assertIn('seal_checked_only', guard)
        conn = (PHONE / 'src/screens/ConnectionScreen.java').read_text(encoding='utf-8')
        self.assertIn('serverChecked()', conn)

    def test_docs_mention_sealed_and_checked_identity(self):
        en_guide = (ROOT / 'docs/vpn/double-protection.md').read_text(encoding='utf-8')
        ru_guide = (ROOT / 'docs/vpn/double-protection.ru.md').read_text(encoding='utf-8')
        en_manual = (ROOT / 'docs/program/manual.en.md').read_text(encoding='utf-8')
        ru_manual = (ROOT / 'docs/program/manual.ru.md').read_text(encoding='utf-8')
        self.assertIn('Sealed', en_guide)
        self.assertIn('Закрытая', ru_guide)
        self.assertIn('Only with a checked identity', en_guide)
        self.assertIn('Только с проверкой сервера', ru_guide)
        self.assertIn('Sealed', en_manual)
        self.assertIn('Закрытая', ru_manual)


class OneKeyOneWay(unittest.TestCase):
    """Cloudflare answers only the way that has greeted it last with a key, so two ways of one key never greet together."""

    def test_the_core_asks_sealed_ways_one_after_the_other(self):
        engine = ROOT / 'native/android-vpn/engine'
        session, health, policy = ((engine / name).read_text(encoding='utf-8') for name in ('session.go', 'health.go', 'policy.go'))
        self.assertIn('rows = append(rows, oneByOne(', session)
        self.assertIn('node.Type() == C.WireGuard && !r.isSealed()', session)  # a spare does not greet at the start
        self.assertRegex(health, r'if p\.request\.isSealed\(\) \{\s+return p\.relieve\(\)')
        self.assertRegex(policy, r'if r\.isSealed\(\) \{\s+//[^\n]+\s+groups = append\(groups, map\[string\]any\{"name": autoGroup, "type": "select"')

    def test_a_search_beside_a_running_connection_has_a_key_of_its_own(self):
        search = ROOT / 'native/android-vpn/src/search'
        run, warp = ((search / name).read_text(encoding='utf-8') for name in ('AutoRun.java', 'Warp.java'))
        self.assertIn('Warp.free(context, busy)', run)
        self.assertIn('TunnelService.openSession() && Pairs.chosenWarp(state)', run)
        forget = warp[warp.index('public static void forget('):warp.index('public static void cleared(')]
        self.assertIn('new String[]{SECOND, FILE}', forget)  # the consent taken back deletes both
