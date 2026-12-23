"""What the page "How safe is it?" says: the same on the computer, on the phone and in the guide, and true for the code."""
import json
import re
import unittest
from xml.etree import ElementTree

from proxy_workbench.unblock import formats, profile
from tests.web_support import ROOT, node_ok

KEY = 'workspace.unblock.safe.'
#: Where the phone does something else, or knows more to say, it has words of its own: part of each, which has to stay there.
PHONE = {
    'free.sees': ('Your provider too when the server does not encrypt', 'Если сервер не шифрует, то и ваш провайдер'),
    'forged.text': ('six well-known sites again every 5 to 10 minutes', 'раз в 5–10 минут снова проверяет шесть известных сайтов'),
    'plain.text': ('opens the https:// version of such a page or stops it', 'открывает такую страницу по https:// или останавливает её'),
    'two.text': ('if both belong to one person.', 'если оба держит один человек.'),     # it takes no second server without encryption
    'who.note': ('a stranger runs it', 'его держит незнакомый человек'),                 # it never says "key"
}
SHORTER = {'who.note', 'lock.text', 'plain.text', 'two.text'}     # The guide says these with other words around them.
OUTSIDE = {'title', 'copied', 'sees', 'good', 'never', 'rules.law', 'rules.fair', 'rules.licence', 'who', 'lock', 'forged', 'plain', 'two'}


def computer(language):
    address = json.dumps((ROOT / f'frontend/app/{language}.mjs').as_uri())
    names = json.loads(node_ok(f'import({address}).then(words => process.stdout.write(JSON.stringify(words.default)));'))
    return {name[len(KEY):]: text for name, text in names.items() if name.startswith(KEY)}


class WordTests(unittest.TestCase):
    maxDiff = None

    def test_the_phone_says_the_same(self):
        for language, folder in (('en', 'values'), ('ru', 'values-ru')):
            rows = ElementTree.parse(ROOT / 'native/android-vpn/res' / folder / 'risk.xml').getroot()
            phone = {row.get('name'): row.text for row in rows}
            words = {'risk_' + name.replace('.', '_'): text for name, text in computer(language).items()}
            for name, own in PHONE.items():
                key = 'risk_' + name.replace('.', '_')
                self.assertIn(own[language == 'ru'], phone[key])
                self.assertNotEqual(phone.pop(key), words.pop(key), key + ' is the same now, so it needs no exception')
            self.assertEqual(phone, words, language)

    def test_the_guide_says_the_same(self):
        for language, end in (('en', 'md'), ('ru', 'ru.md')):
            guide = re.sub(r'[`*]', '', (ROOT / f'docs/start/is-it-safe.{end}').read_text(encoding='utf-8')).replace("'", '’')
            for name, text in computer(language).items():
                if name not in OUTSIDE | SHORTER:
                    self.assertIn(text.rstrip('.'), guide, (language, name))

    def test_the_first_question_on_the_phone_says_what_the_owner_sees(self):
        # A person agrees here, so the main fact has to stand here and not only behind the link.
        screen = (ROOT / 'native/android-vpn/src/FirstScreen.java').read_text(encoding='utf-8')
        name = re.search(r'TextView risk = ui\.type\(page,t\("(\w+)"\)', screen)[1]
        for folder, owner, password in (('values', 'sees which sites you open', 'Do not enter passwords'),
                                        ('values-ru', 'видит, какие сайты вы открываете', 'Не вводите')):
            texts = {row.get('name'): row.text for path in (ROOT / 'native/android-vpn/res' / folder).glob('*.xml')
                     for row in ElementTree.parse(path).getroot().iter('string')}
            self.assertIn(owner, texts[name])
            self.assertIn(password, texts[name])

    def test_no_sign_that_browsers_no_longer_show(self):
        # Chrome has had no lock in the address bar since version 117. It marks only pages without encryption.
        for language, lock, mark in (('en', 'lock', 'Not secure'), ('ru', 'замок|замк', 'Не защищено')):
            words = computer(language)
            self.assertNotRegex(' '.join(words.values()).lower(), rf'\b(?:{lock})')
            for name in ('lock.text', 'after.note'):
                self.assertIn(mark, words[name])

    def test_ordinary_pages_stop_only_at_servers_that_the_app_has_found(self):
        options = profile.Options(allow_public=True)
        for source, stopped in (('public', True), ('personal', False)):
            for text in ('trojan://pw@example.com:443?sni=example.com#a', 'socks5://203.0.113.9:1080'):
                node = formats.parse(text, source).nodes[0]
                rules = profile._rules(profile.plan([node], options), options).lines
                # One rule for all ports without encryption. The ordinary pages are the first of them.
                self.assertIn(80, profile.PLAIN_PORTS)
                refused = 'DST-PORT,' + '/'.join(map(str, profile.PLAIN_PORTS)) + ',REJECT'
                self.assertEqual(refused in rules, stopped, (source, text, rules))
        self.assertIn('Through a key that you add yourself they do open', computer('en')['plain.text'])

    def test_two_servers_are_no_help_when_the_second_does_not_encrypt(self):
        # The app accepts such a pair, so the page has to say it.
        first, second = (formats.parse(text, 'personal').nodes[0]
                         for text in ('trojan://pw@example.com:443?sni=example.com#a', 'socks5://203.0.113.9:1080'))
        route = profile.plan([first, second], profile.Options(chain=(first.key, second.key)))
        self.assertEqual([link.node.kind for link in route.links], ['trojan', 'socks5'])
        self.assertIn('a proxy without encryption', computer('en')['two.text'])


if __name__ == '__main__':
    unittest.main()
