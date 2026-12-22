"""The buttons that the short guides name in bold are the ones that the pages show."""
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree

from proxy_workbench.unblock.share_words import WORDS
from proxy_workbench.workspace_yaml import loads_yaml

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / 'docs'
STRING = r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\''
#: Names on the screens of Windows, macOS, iOS, Android, Linux and Telegram, names of products, and numbers of an example.
ELSEWHERE = dict(
    en='''Settings|Network & internet|Proxy|Manual proxy setup|Use a proxy server|Quit Proxy Workbench|Yes|System Settings|Network
        |Details|Proxies|Web proxy (HTTP)|Secure web proxy (HTTPS)|OK|Personal Hotspot|Wi-Fi|Configure Proxy|Automatic|URL|Save
        |Off|Show Details|visit this website|Allow|Install|About phone|Workbench VPN|Android|iPhone|Debian|Ubuntu
        |Block connections without VPN|Apps|Installed apps|Proxy Workbench|Uninstall|Applications|Advanced|Connection type|Disable proxy|Connect Proxy|Cloudflare WARP|Found 7 / 20|84 ms''',
    ru='''Параметры|Сеть и Интернет|Прокси-сервер|Настройка прокси вручную|Использовать прокси-сервер|Quit Proxy Workbench|Да
        |Системные настройки|Сеть|Подробнее|Прокси|Веб-прокси (HTTP)|Защищенный веб-прокси (HTTPS)|ОК|Настройки|Wi-Fi
        |Настройка прокси|Авто|URL|Сохранить|Выкл|Разрешить|Установить|О телефоне|Workbench VPN|Android
        |iPhone|Debian|Ubuntu|Блокировать соединения без VPN|Приложения|Установленные приложения|Proxy Workbench|Удалить|Программы|Продвинутые настройки|Тип соединения|Отключить прокси|Подключить прокси|Cloudflare WARP|Найдено 7 / 20|84 мс''')

#: The page of the phone that is being built (quality/phone-more). Take this out when its words are in the application.
COMING = dict(en='AI services', ru='ИИ-сервисы')


def plain(text):
    """One spelling of spaces and hyphens, without a full stop and without the place for a name at the end."""
    text = text.replace('\u2011', '-').replace('\xa0', ' ')
    return re.sub(r'\s*(?:\{\w+\}|%\d\$s)$', '', text).strip().rstrip('.:')


def shown(code):
    """{key: text} of the pages on the computer, of the page for an iPhone and of the application for Android."""
    ui = (ROOT / 'proxy_workbench' / 'ui' / 'quick-start.js').read_text(encoding='utf-8')
    pairs = re.findall(rf"^\s*'([\w.-]+)':\s*({STRING})", (ROOT / 'frontend' / 'app' / f'{code}.mjs').read_text(encoding='utf-8'), re.M)
    pairs += enumerate(re.findall(STRING, re.search(rf'^ +{code}: \[(.*)\],$', ui, re.M)[1]))
    found = {key: re.sub(r'\\(.)', r'\1', text[1:-1]) for key, text in pairs}
    found |= {f'iphone.{key}': text for key, text in WORDS[code].items()}
    folder = ROOT / 'native' / 'android-vpn' / 'res' / ('values' if code == 'en' else f'values-{code}')
    for file in folder.glob('*.xml'):
        found |= {'phone.' + item.get('name'): re.sub(r'\\(.)', r'\1', ''.join(item.itertext()))
                  for item in ElementTree.parse(file).iter('string')}
    return {key: plain(text) for key, text in found.items()}


def named(line):
    """Bold words that name something on a screen. A bold sentence at the beginning of a line names nothing."""
    for match in re.finditer(r'\*\*(.+?)\*\*', line):
        bold, begins = match[1], re.fullmatch(r'\s*(?:[->] |\d+\. )?', line[:match.start()])
        if button := re.fullmatch(r'(?:The \w+ you need|Нужн\w+ \w+): (.+)', bold):
            bold = button[1]
        elif begins and bold[-1] in '.:,?”»':
            continue
        yield from map(plain, bold.split(' → '))


def quoted(line):
    """Messages that a bold sentence repeats, such as **“This is a guess.”**"""
    return [plain(words) for bold in re.findall(r'^\s*- \*\*(.+?)\*\*', line) for words in re.findall(r'[“«](.+?)[”»]', bold)]


def meant(guide, part, line, pages):
    """The pages that a line can mean: the application for Android has words of its own for the same things."""
    phone = guide.startswith('phone-android') or 'Android' in part
    computer = not phone or re.search('computer|компьютер', line)
    return [text for key, text in pages.items() if (phone or 'Android' in line if str(key).startswith('phone.') else computer)]


SHOWN = {code: shown(code) for code in ELSEWHERE}


@unittest.skipUnless(all('workspace.unblock.own.check' in texts and 'phone.own_check' in texts for texts in SHOWN.values()),
                     'the new pages of the computer and of the phone are not in this tree yet')
class GuideNames(unittest.TestCase):
    def texts(self, code):
        guides = [path for path in (DOCS / 'start').glob('*.md') if path.name.partition('.')[2] == ('md' if code == 'en' else f'{code}.md')]
        self.assertGreater(len(guides), 20)
        yield from ((path.name, path.read_text(encoding='utf-8')) for path in guides)
        manual = (DOCS / f'manual.{code}.md').read_text(encoding='utf-8')
        yield 'manual', manual[manual.index('<a id="open"></a>'):manual.index('<a id="check"></a>')]
        readme = loads_yaml((ROOT / 'packaging' / 'readme' / f'{code}.yml').read_bytes())
        yield 'README', '\n'.join(text for key, text in readme.items() if '.step' in key)

    def test_every_name_and_every_message_is_on_a_page(self):
        for code, pages in SHOWN.items():
            elsewhere = {name.strip() for name in ELSEWHERE[code].split('|')} | {COMING[code]}
            for guide, text in self.texts(code):
                with self.subTest(language=code, guide=guide):
                    unknown, part = [], ''
                    for line in text.splitlines():
                        part = line if line.startswith('## ') else part
                        page = meant(guide, part, line, pages)
                        unknown += [name for name in named(line) if name not in page and name not in elsewhere]
                        unknown += [words for words in quoted(line) if not any(words in whole for whole in page)]
                    self.assertEqual(unknown, [])


if __name__ == '__main__':
    unittest.main()
