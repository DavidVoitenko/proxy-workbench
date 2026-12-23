"""The picture of a result: its QR code, its words, and that nothing about the person can get into it."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

from proxy_workbench.base import branding
from proxy_workbench.unblock.sharing.share import qr_matrix

ROOT = Path(__file__).resolve().parents[3]
UI = ROOT / 'proxy_workbench' / 'ui'
SCRIPT = (UI / 'result-card.js').read_text(encoding='utf-8')
CHECK = (UI / 'line-check.js').read_text(encoding='utf-8')
# The script as the page has it, without a page. Every element is the same silent stand-in.
STAND = '''
const nothing = new Proxy(function () {}, {get: (_, name) => name === Symbol.iterator ? [][Symbol.iterator].bind([]) : name === 'value' ? '' : nothing,
  set: () => true, apply: () => nothing});
var window = globalThis, lang = 'en', state = {}, $ = () => nothing, document = {addEventListener() {}, createElement: () => nothing, querySelector: () => nothing};
const words = JSON.parse(process.argv[1]);
var t = (key, values = {}) => words[lang][key].replace(/\\{(\\w+)\\}/g, (_, name) => values[name]);
var fmt = value => new Intl.NumberFormat(lang).format(value), ms = value => value + ' ms', getCountryName = code => new Intl.DisplayNames([lang], {type: 'region'}).of(code);
'''


def dictionary(code):
    source = (ROOT / 'frontend' / 'app' / f'{code}.mjs').read_text(encoding='utf-8')
    pairs = re.findall(r"^    '(card\.[\w.]+|col\.mbps)': (\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'),$", source, re.M)
    return {key: json.loads(text) if text[0] == '"' else text[1:-1] for key, text in pairs}


class Words(unittest.TestCase):
    def test_the_code_leads_to_the_project(self):
        rows = re.search(r"const CODE = \((.*?)\)\.split", SCRIPT, re.S)[1]
        found = [[bit == '1' for bit in f'{int(row, 16):033b}'] for row in ''.join(re.findall("'(.*?)'", rows)).split()]
        project = re.search(r"const PROJECT = '(.*?)'", SCRIPT)[1]
        self.assertEqual(project, branding.PROJECT_URL)
        self.assertEqual(found, qr_matrix(project))

    def test_every_word_is_there_in_both_languages(self):
        used = set(re.findall(r"label\('(\w+)'", SCRIPT)) | {'safeVpn', 'safeProxies'}
        for page in ('result-card', 'unblock', 'scan'):
            used |= set(re.findall(r'data-i18n(?:-aria-label)?="card\.(\w+)"', (ROOT / 'frontend/index' / f'{page}.html').read_text(encoding='utf-8')))
        for code in ('en', 'ru'):
            with self.subTest(code=code):
                self.assertEqual({key[5:] for key in dictionary(code) if key.startswith('card.')}, used)

    def test_no_address_and_no_provider_can_get_in(self):
        """The check gives the picture chosen facts, and none of them names the person or the server."""
        given = re.search(r'function shareable\(\) \{(.*?)\n  \}', CHECK, re.S)[1]
        self.assertEqual(set(re.findall(r'(\w+): ', given.partition('return {')[2])),
                         {'down', 'least', 'share', 'delay', 'free', 'clean', 'hidden', 'country'})
        for word in ('.provider', '.address.address', 'resolvers', 'current?.name', 'server'):
            self.assertNotIn(word, given.partition('return {')[2])
        self.assertIsNone(re.search(r'fetch\((?!\'/api/download/ranked\.json\')|XMLHttpRequest|sendBeacon|WebSocket', SCRIPT.replace('guiFetch', 'fetch')))

    @unittest.skipUnless(shutil.which('node'), 'needs Node.js')
    def test_the_text_beside_the_picture(self):
        code = STAND + SCRIPT + '''
const line = {down: 142.3, least: false, share: .8, delay: 84, country: 'JP', clean: true, hidden: true, free: true};
const found = {count: 50, seconds: 5.93, countries: ['DE', 'US', 'DE', '', null]};
const out = {};
for (lang of ['en', 'ru']) out[lang] = [
  pwbCard.words(pwbCard.line(line), true), pwbCard.words(pwbCard.line(line), false),
  pwbCard.words(pwbCard.line({down: 48, least: true, delay: 84, country: 'secret.example', provider: 'My provider', address: '203.0.113.7'}), true),
  ...[found, {...found, seconds: 0, countries: []}, {...found, seconds: 21}, {...found, seconds: 131}].map(facts => pwbCard.words(pwbCard.proxies(facts), true))].map(text => text.split('\\n'));
console.log(JSON.stringify(out));'''
        done = subprocess.run(['node', '-e', code, json.dumps({name: dictionary(name) for name in ('en', 'ru')})], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        said = json.loads(done.stdout)
        for rows in said.values():
            for row in rows:
                self.assertEqual(row[2], branding.PROJECT_URL)
        self.assertEqual([row[0] for row in said['en']], [
            'My VPN right now: 142 Mbit/s · Japan · clean address · no leaks · free',
            'My VPN right now: 142 Mbit/s · clean address · no leaks · free · 84 ms',
            'My VPN right now: > 48 Mbit/s · 84 ms',
            'Working proxies found: 50 in 6 seconds · countries: 2 · free',
            'Working proxies found: 50 · free',
            'Working proxies found: 50 in 21 seconds · countries: 2 · free',
            'Working proxies found: 50 in 3 minutes · countries: 2 · free'])
        self.assertEqual(said['ru'][0][0], 'Мой VPN сейчас: 142 Мбит/с · Япония · адрес чистый · утечек нет · бесплатно')
        self.assertEqual(said['ru'][3][0], 'Нашлось рабочих прокси: 50 за 6 секунд · стран: 2 · бесплатно')
        self.assertRegex(said['ru'][5][0], r'за 21\s(с|сек\.) ')      # Not "за 21 секунда".


if __name__ == '__main__':
    unittest.main()
