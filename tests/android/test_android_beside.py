# SPDX-License-Identifier: GPL-3.0-only
"""Static checks for local-network VPN sharing (beside) texts, Java wiring, Go engine rules and guides."""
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
PLACEHOLDER = re.compile(r'%(.)(\$s)?')


def load_beside(folder):
    path = PHONE / 'res' / folder / 'beside.xml'
    rows = ET.parse(path).getroot().findall('string')
    result = {}
    for row in rows:
        name = row.get('name')
        assert name not in result, f'Duplicate {name} in {path}'
        result[name] = row.text or ''
    return result


class BesideTexts(unittest.TestCase):
    def setUp(self):
        self.en = load_beside('values')
        self.ru = load_beside('values-ru')

    def test_both_files_have_identical_beside_keys_and_clean_values(self):
        self.assertEqual(set(self.en), set(self.ru))
        self.assertGreaterEqual(len(self.en), 30)
        for lang, table in (('en', self.en), ('ru', self.ru)):
            for name, text in table.items():
                with self.subTest(lang=lang, name=name):
                    self.assertTrue(name.startswith('beside_'), f'{name} must start with beside_')
                    self.assertTrue(text.strip() and text == text.strip())
                    self.assertNotIn('!', text)
                    self.assertNotIn("'", text)
                    self.assertNotIn('"', text)
                    self.assertNotIn('  ', text)
                    self.assertNotRegex(text, ONE_COUNTRY)
                    self.assertNotRegex(text, KEY_WORD)
                    en_ph = []
                    for match in PLACEHOLDER.finditer(self.en[name]):
                        self.assertIsNotNone(match.group(2), f'Unnumbered placeholder in en {name}: {self.en[name]}')
                        en_ph.append(match.group(1))
                    ph = []
                    for match in PLACEHOLDER.finditer(text):
                        self.assertIsNotNone(match.group(2), f'Unnumbered placeholder in {lang} {name}: {text}')
                        ph.append(match.group(1))
                    self.assertEqual(sorted(ph), sorted(en_ph))

    def test_exact_required_words(self):
        self.assertEqual(self.ru['beside_title'], 'Раздать VPN')
        self.assertEqual(self.en['beside_title'], 'Share the VPN')
        self.assertEqual(self.ru['beside_ask_device'], 'Новое устройство %1$s. Это ваше?')
        self.assertEqual(self.en['beside_ask_device'], 'New device %1$s. Is it yours?')
        self.assertEqual(self.ru['beside_allow'], 'Да, разрешить')
        self.assertEqual(self.en['beside_allow'], 'Yes, allow')
        self.assertEqual(self.ru['beside_deny'], 'Нет')
        self.assertEqual(self.en['beside_deny'], 'No')
        self.assertEqual(self.ru['beside_disconnect'], 'Отключить')
        self.assertEqual(self.en['beside_disconnect'], 'Disconnect')

    def test_all_beside_keys_are_referenced_in_src(self):
        java_text = '\n'.join(p.read_text(encoding='utf-8') for p in (PHONE / 'src').rglob('*.java'))
        used = set(re.findall(r'"(beside_[a-z0-9_]+)"', java_text))
        self.assertEqual(used, set(self.en))
        self.assertEqual(used, set(self.ru))


class BesideWiring(unittest.TestCase):
    def test_beside_java_is_pure_jvm_java8_and_registered(self):
        src = (PHONE / 'src/session/Beside.java').read_text(encoding='utf-8')
        self.assertIsNone(re.search(r'^import android|android\.os\.|Context context|extends Screen', src, re.M))
        self.assertNotIn('List.of(', src)
        self.assertNotIn('Map.of(', src)
        self.assertNotIn('.isBlank(', src)
        self.assertIn('MAX_ASKING = 16', src)
        self.assertIn('DEFAULT_PORT = 8899', src)
        build_sh = (PHONE / 'build.sh').read_text(encoding='utf-8')
        self.assertIn('session.BesideTest', build_sh)

    def test_screen_and_service_wiring_and_safety(self):
        screen = (PHONE / 'src/screens/ShareVpnScreen.java').read_text(encoding='utf-8')
        self.assertNotIn('app.connect()', screen)
        self.assertIn('HomeScreen.press(app)', screen)
        self.assertIn('new GiveScreen(null)', screen)
        self.assertIn('app::networks', screen)
        self.assertIn('app.copy(', screen)
        self.assertIn('Beside.pacUrl(', screen)
        self.assertIn('t("beside_pac")', screen)
        self.assertIn('beside_honest_text', screen)
        self.assertIn('beside_honest_off', screen)
        self.assertNotIn('String saved() { return null; }', screen)

        service = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        self.assertEqual(service.count('new Notification.Builder('), 5)
        self.assertEqual(service.count('setSmallIcon(icon('), 5)
        self.assertIn('Beside.statusNote(', service)
        self.assertIn('resetBeside();', service)
        self.assertIn('onLinkPropertiesChanged(', service)
        self.assertIn('Beside.stillAvailable(', service)

        core_session = (PHONE / 'src/session/CoreSession.java').read_text(encoding='utf-8')
        self.assertIn("tag == 'L'", core_session)
        self.assertIn('public synchronized boolean beside(', core_session)

        for rel in (
            'src/session/Beside.java',
            'src/session/CoreSession.java',
            'src/TunnelService.java',
            'src/screens/ShareVpnScreen.java',
        ):
            code = (PHONE / rel).read_text(encoding='utf-8')
            self.assertNotRegex(code, r'\bandroid\.util\.Log\b|printStackTrace|System\.(?:out|err)\.', rel)

    def test_engine_beside_rules_and_tests_present(self):
        go = (PHONE / 'engine/beside.go').read_text(encoding='utf-8')
        self.assertRegex(go, r'besideDefaultPort\s*=\s*8899')
        self.assertRegex(go, r'besideMaxAsking\s*=\s*16')
        self.assertRegex(go, r'besideMaxPerDevice\s*=\s*32')
        self.assertRegex(go, r'besideMaxConns\s*=\s*128')
        self.assertRegex(go, r'besideMaxHeader\s*=\s*32 << 10')
        self.assertIn('net.Listen("tcp4"', go)
        self.assertIn('Type:    C.TUN', go)
        self.assertNotIn('C.INNER', go)
        self.assertIn('veiled.Load().lifted(', go)
        self.assertIn('ward.Load().banned(', go)
        self.assertIn('198.18.0.0/15', go)
        self.assertIn('besideAllowLoopback = false', go)
        self.assertIn('tunnel.Tunnel.HandleTCPConn', go)

        main_go = (PHONE / 'engine/main.go').read_text(encoding='utf-8')
        self.assertIn("case b[0] == 'L':", main_go)
        self.assertIn('activeBeside.Load()', main_go)

        health_go = (PHONE / 'engine/health.go').read_text(encoding='utf-8')
        self.assertIn('newBesideHub(', health_go)
        self.assertIn('activeBeside.CompareAndSwap(', health_go)

        policy_go = (PHONE / 'engine/policy.go').read_text(encoding='utf-8')
        self.assertNotIn('MixedPort', policy_go)

        go_test = (PHONE / 'engine/beside_test.go').read_text(encoding='utf-8')
        for fn in (
            'TestBesideListenValidationAndFallback',
            'TestBesideRefusedStranger',
            'TestBesideAllowedDevice',
            'TestBesidePrivateTargetsRefused',
            'TestBesideStopClosesConnections',
            'TestBesideNoDirectWayWhileHiding',
        ):
            self.assertIn(f'func {fn}(', go_test)

        udp_go = (PHONE / 'engine/beside_udp.go').read_text(encoding='utf-8')
        for token in (
            'besideMaxUDPDatagram',
            'besideMaxUDPTargetsPerDevice',
            'besideUDPIdleTimeout',
            'besideMaxUDPMemory',
            'carrierHasUDP',
            'besideTargetAllowed',
        ):
            self.assertIn(token, udp_go)

        udp_test = (PHONE / 'engine/beside_udp_test.go').read_text(encoding='utf-8')
        for fn in (
            'TestBesideUDPAssociateAndEcho',
            'TestBesideUDPStrangerDatagram',
            'TestBesideUDPPrivateTargetsAndDNSRefused',
            'TestBesideUDPFragmentRefused',
            'TestBesideUDPTCPCloseEndsRelay',
            'TestBesideUDPNoUDPServerAndRules',
            'TestBesideUDPLimits',
        ):
            self.assertIn(f'func {fn}(', udp_test)

    def test_guides_have_android_phone_section(self):
        en = (ROOT / 'docs/start/tv-console-router.md').read_text(encoding='utf-8')
        ru = (ROOT / 'docs/start/tv-console-router.ru.md').read_text(encoding='utf-8')
        self.assertIn('## From an Android phone', en)
        self.assertIn('## С телефона Android', ru)
        self.assertIn('Share the VPN', en)
        self.assertIn('Раздать VPN', ru)
        import json
        words = json.loads((PHONE / 'engine/beside_words.json').read_text(encoding='utf-8'))
        self.assertIn('Настройка прокси → Авто.', words['ru']['ios_step_3'])
        self.assertNotIn('Автоматически', words['ru']['ios_step_3'])

    def test_beside_watches_hotspot_drop_and_share_screen_handles_pool_or_failed(self):
        service = (PHONE / 'src/TunnelService.java').read_text(encoding='utf-8')
        self.assertIn('besideTick', service)
        self.assertIn('public static void checkBeside()', service)
        close = service[service.index('private void closeTunnel()'):service.index('private void end(')]
        self.assertIn('main.removeCallbacks(besideTick);', close)
        check = service[service.index('private void checkBesideNow()'):service.index('private static void notifyBesideChanged()')]
        worker_start = check.index('new Thread(() -> {')
        main_post = check.index('main.post(() -> {')
        worker_part = check[worker_start:main_post]
        main_part = check[main_post:]
        self.assertIn('List<String> addresses = Beside.localAddresses();', worker_part)
        self.assertIn('Beside.stillAvailable(shared.host, addresses)', worker_part)
        self.assertIn('beside.dropSuspendedIfUnavailable(addresses)', main_part)
        self.assertNotIn('Beside.localAddresses()', main_part)
        screen = (PHONE / 'src/screens/ShareVpnScreen.java').read_text(encoding='utf-8')
        resumed = screen[screen.index('@Override public void resumed()'):]
        self.assertIn('TunnelService.checkBeside();', resumed)
        build = screen[screen.index('@Override public void build()'):screen.index('private void showAsking(')]
        self.assertIn('t("disconnect_first")', build)
        self.assertIn('app.starting() || AutoRun.view().running() || (open && TunnelService.health.busy())', build)


if __name__ == '__main__':
    unittest.main()
