"""The buttons that the short guides name in bold are the ones that the pages show."""
from functools import cache
import ast
import json
from pathlib import Path
import re
from runpy import run_path
import unicodedata
import unittest
from xml.etree import ElementTree

from proxy_workbench.unblock.sharing.share_words import WORDS
from proxy_workbench.workspace.yaml import loads_own_texts, loads_yaml

ROOT = Path(__file__).resolve().parents[3]
TREE = run_path(str(ROOT / 'packaging/help_tree.py'))
DOCS = ROOT / 'docs'
STRING = r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\''
#: Names on the screens of Windows, macOS, iOS, Android, Linux and Telegram, of Hiddify 5.9 and Karing 1.2, of the page with
#: the servers, names of products, and numbers of an example. The messages about an installation are those of Android 16.
ELSEWHERE = dict(
    en='''Clear sign-in info|Networking|Security|Advanced settings|Settings|Network & internet|Proxy|Manual proxy setup|Use a proxy server|Quit Proxy Workbench|Yes|System Settings|Network
        |Details|Proxies|Web proxy (HTTP)|Secure web proxy (HTTPS)|OK|Personal Hotspot|Wi-Fi|Configure Proxy|Automatic|URL|Save
        |Off|Show Details|visit this website|Allow|Install|About phone|Workbench VPN|Android|iPhone|Debian|Ubuntu
        |Block connections without VPN|Apps|Installed apps|Proxy Workbench|Uninstall|Applications|Advanced|Connection type|Disable proxy|Connect Proxy|Cloudflare WARP|Found 7 / 20|84 ms|HTTP|SOCKS5|OS Only|Rescue|Reset Root Password|Shell Users|Passwordless Sudo
        |Hiddify Proxy & VPN|Region|Other|Start|+|Clipboard|Tap to connect|Connected|Karing|Happ|Add to Karing|sing-box|Clash Mi|Add to sing-box|Auto Update|i|Accept & Continue|Next
        |Country Or Region|Done|Import From Clipboard|Add Profile Link|Remark|Added successfully|Ok|My Profiles
        |Countries|Copy link|mirror|Hiddify|Add profile?|Get started|Security and privacy|Auto Blocker|There was a problem parsing the package
        |App not installed as app isn’t compatible with your phone
        |App not installed as package conflicts with an existing package
        |DNS|Manual|Ethernet cable|4.11 or newer|IP|not|IP setting|DNS setting|All Settings|Wired Connection (Ethernet)|Set Automatically
        |Internet Protocol Version 6 (TCP/IPv6)|Build number|System|Developer options|USB debugging|Software information|OS version
        |Additional settings|Install via USB|Configure IP|Configure DNS|IP Address|Subnet Mask|Downloads|Shortcuts|On a device with a browser|For a console without a browser
        |Through the VPN|Refused|fixed address|without internet|macOS and Linux|Windows PowerShell 5.1 or later|Choose a version|Remove the app and keep your data|Automation|App|Is Opened|Run Immediately
        |New Blank Automation|ON|Is Closed|Connect On Demand|Always keep connected|Always-on VPN|Modify network|Advanced options
        |Opens in 53 of 55 countries|General|VPN & Device Management|Delete VPN|Remove App|Delete Profile|VPN|Forget
        |Google Play|Manage apps & devices|Manage|System Settings|Remove Configuration|Connect on demand|Device Management
        |Set up|Use setup script|Wi-Fi|Ethernet|Edit|IP assignment|Automatic (DHCP)|Subscriptions|Cancel Subscription
        |Cancel subscription|Request a refund|Payments & subscriptions|Budget & order history|Report a problem|Happ - Proxy Utility for TV
        |About|Safari|Profile Downloaded|Remove Profile|App store|Add-ons|Proxy Workbench Home|Configuration|Config Manage
        |Device Options|System Updates|Security & Privacy|Apps from Unknown Sources
        |System type|More info|Run anyway|Extract all|Privacy & Security|Open Anyway|GNOME|KDE Plasma|Services
        |Advertise exit node|Exit Node|Open to LAN|Multiplayer|Direct Connection|Storage and data|New Profile|Scan QR Code
        |Import|Create|Install Network Extension|On Demand Rules|Always On|Always Allow|Login Items|Moonlight|Steam Link
        |Auto-Join|Allowed Apps & Features|CarPlay|Forget This Car|DNS server assignment|Set VPN|Check VPN|YouTube|Gemini
        |VPN servers|Fastest|Where ChatGPT and other AI open|All proxies''',
    ru='''Открыть|Заменить|Разрешать всегда|Объекты входа|Извлечь все|Moonlight|Steam Link|Импорт|Создать|Установить сетевое расширение|Запуск по требованию|Всегда запускать|Новая конфигурация|Сканировать QR-код|Автообновление|Группы|Режим
        |Дополнительные параметры|Очистить данные для входа|Безопасность|Параметры|Сеть и Интернет|Прокси-сервер|Настройка прокси вручную|Использовать прокси-сервер|Quit Proxy Workbench|Да
        |Системные настройки|Сеть|Подробнее|Прокси|Веб-прокси (HTTP)|Защищенный веб-прокси (HTTPS)|ОК|Настройки|Wi-Fi
        |Настройка прокси|Авто|URL|Сохранить|Выкл|Разрешить|Установить|О телефоне|Workbench VPN|Android
        |iPhone|Debian|Ubuntu|Блокировать соединения без VPN|Приложения|Установленные приложения|Proxy Workbench|Удалить|Программы|Продвинутые настройки|Тип соединения|Отключить прокси|Подключить прокси|Cloudflare WARP|Найдено 7 / 20|84 мс|HTTP|SOCKS5|OS Only|Rescue|Reset Root Password|Shell Users|Passwordless Sudo|Удалите
        |Hiddify Proxy & VPN|Регион|Другой|Начать|+|Буфер обмена|Нажмите для подключения|Подключено|Karing|Happ|Добавить в Karing|sing-box|Clash Mi|Добавить в sing-box|Auto Update|i|Подключаться по требованию|Дальше
        |Принять и продолжить|Страна или регион|Готово|Импорт из буфера обмена|Добавление подписки|Примечание
        |Добавлено успешно|Ок|Профили|Страны|Копировать|зеркало|Hiddify|Добавить профиль?|OK|Безопасность и конфиденциальность|Auto Blocker
        |Не удалось обработать пакет|Приложение не установлено, так как оно несовместимо с вашим телефоном
        |Приложение не установлено, так как оно конфликтует с другим пакетом
        |DNS|кабелем Ethernet|4.11 или новее|IP|не|Параметры IP|Настройки DNS|Все настройки|Проводное подключение (Ethernet)|Установить автоматически
        |IP версии 6 (TCP/IPv6)|IPv4|Номер сборки|Система|Для разработчиков|Отладка по USB|Отладку по USB|Сведения о ПО|Версия ОС
        |Расширенные настройки|Установка через USB|Настройка IP|Настройка DNS|IP-адрес|Маску подсети|Маршрутизатор|Загрузки|Вручную|На устройстве с браузером|Для приставки без браузера
        |Через VPN|Отказано|постоянный адрес|без интернета|macOS и Linux|Windows PowerShell 5.1 и новее|Команды|Автоматизация|Открывается|Немедленный запуск
        |Новая пустая автоматизация|ON|Закрывается|Подключение по запросу|Всегда поддерживать подключение|Always-on VPN
        |Сеть и интернет|Изменить сеть|Открывается в 53 из 55 стран|Основные|VPN и управление устройством|Delete VPN
        |Удалить приложение|Удалить профиль|VPN|Постоянная VPN|Google Play|Управление приложениями и устройством|Управление
        |Удалить конфигурацию|Подключать по запросу|Управление устройством|Настройка|Использовать сценарий установки|Ethernet
        |Изменить|Назначение IP|Автоматически (DHCP)|Подписки|Отменить подписку|Запросить возврат средств|Платежи и подписки
        |Бюджет и история заказов|Сообщить о проблеме|Happ - Proxy Utility for TV|Settings|Network|Configure IP|Manual|Configure DNS|Automatic
        |Об этом устройстве|Safari|Профиль загружен|Магазин приложений|Дополнения|Proxy Workbench Home|Конфигурацию|Запустить|Config Manage|Upload
        |Device Options|System Updates|Security & Privacy|Apps from Unknown Sources
        |Выполнить в любом случае|Извлечь всё|Yes|No|Пуск|Конфиденциальность и безопасность|Всё равно открыть
        |GNOME|KDE Plasma|Службы|О системе|Advertise exit node|Exit Node|Открыть для сети|Сетевая игра
        |Прямое подключение|Данные и хранилище|New Profile|Scan QR Code|Автоподключение|Разрешённые приложения и функции|CarPlay
        |Забыть этот автомобиль|Назначение DNS-сервера|Проверить VPN|YouTube|Gemini|VPN-серверы|Лучший отклик
        |Где открываются ChatGPT и другие ИИ|Все прокси''')


def stars(line):
    """The bold words that GitHub shows with their stars: ** beside a sign and directly before or after a letter."""
    def space(char):
        return not char or char.isspace()

    def sign(char):
        return bool(char) and unicodedata.category(char)[0] in 'PS'

    marks = [match.start() for match in re.finditer(r'\*\*', re.sub(r'`[^`]*`', lambda code: 'x' * len(code[0]), line))]
    for begin, end in zip(marks[::2], marks[1::2]):
        before, first, last, after = line[max(begin - 1, 0):begin], line[begin + 2:begin + 3], line[end - 1:end], line[end + 2:end + 3]
        if sign(first) and not space(before) and not sign(before) or sign(last) and not space(after) and not sign(after):
            yield line[begin:end + 2]


def plain(text):
    """One spelling of spaces and hyphens, without a full stop and without the place for a name at the end."""
    text = text.replace('\u2011', '-').replace('\xa0', ' ')
    return re.sub(r'\s*(?:\{\w+\}|\(\{\w+\}\)|%\d\$s)$', '', text).strip().rstrip('.:')


def shown(code):
    """{key: text} of the pages on the computer, of the page for an iPhone and of the application for Android."""
    pairs = re.findall(rf"^\s*'([\w.-]+)':\s*({STRING})", (ROOT / 'frontend' / 'app' / f'{code}.mjs').read_text(encoding='utf-8'), re.M)
    found = {key: re.sub(r'\\(.)', r'\1', text[1:-1]) for key, text in pairs}
    found |= {f'iphone.{key}': text for key, text in WORDS[code].items()}
    folder = ROOT / 'native' / 'android-vpn' / 'res' / ('values' if code == 'en' else f'values-{code}')
    for file in folder.glob('*.xml'):
        found |= {'phone.' + item.get('name'): re.sub(r'\\(.)', r'\1', ''.join(item.itertext()))
                  for item in ElementTree.parse(file).iter('string')}
    # The page that the phone shows to a television or a computer beside it.
    words = json.loads((ROOT / 'native/android-vpn/engine/beside_words.json').read_text(encoding='utf-8'))[code]
    found |= {f'phone.page.{key}': text for key, text in words.items()}
    # The tree of questions of the page "How it works" keeps its few own words beside itself.
    tree = TREE['tree']()['words'][code]
    found |= {f'tree.{key}': text for key, text in tree.items() if isinstance(text, str)}
    found['tree.all'] = TREE['head'](TREE['page']('messages', code), 'title')
    # The button of the page of the site that checks any VPN.
    found['site.check'] = loads_own_texts((DOCS / '_data/vpn_check_deep.yml').read_bytes())[code]['btn_run']
    return {key: plain(text) for key, text in found.items()}


def named(line):
    """Bold words that name something on a screen. A bold sentence at the beginning of a line names nothing."""
    for match in re.finditer(r'\*\*(.+?)\*\*', line):
        bold, begins = match[1], re.fullmatch(r'\s*(?:[->] |\d+\. )?', line[:match.start()])
        if button := re.fullmatch(r'(?:The \w+ you need|Нужн\w+ \w+): (.+)', bold):
            bold = button[1]
        elif begins and bold[-1] in '.:,?”»' or bold[0] in '“«' or len(bold.split()) > 8 or re.fullmatch(r'[$€]?[\d.,]+ ?[$€]?', bold):
            continue        # A sentence, a message, which quoted() looks at, or a price.
        yield from map(plain, bold.split(' → '))


def quoted(line):
    """Messages that a bold sentence repeats, such as **“This is a guess.”**"""
    return [plain(words) for bold in re.findall(r'^\s*- \*\*(.+?)\*\*', line) for words in re.findall(r'[“«](.+?)[”»]', bold)]


@cache
def extension(code):
    """The words of the browser extension, and those of the browsers on the way to it."""
    own = json.loads((ROOT / 'extensions/browser/_locales' / code / 'messages.json').read_text(encoding='utf-8'))
    browsers = dict(en='Developer mode|Load unpacked|Load Temporary Add-on|Reload',
                    ru='Режим разработчика|Загрузить распакованное расширение|Загрузить временное дополнение|Перезагрузить')
    shown = [item['message'].replace('$1', '3').replace('$2', '12') for item in own.values()]
    extra = (ROOT / 'extensions/browser/shared/country-text.js').read_text(encoding='utf-8')
    block = re.search(rf'(?ms)^  {code}: \{{(.*?)^  \}}', extra)[1]
    shown.extend(plain(ast.literal_eval(text)) for text in re.findall(rf'extplus_\w+: ({STRING})', block))
    return shown + [part + '.' for text in shown for part in text.split('. ')] + browsers[code].split('|') + ['ON']  # the badge


@cache
def iphone(code):
    """The words of the site for an iPhone, of the switches inside the profile and of the two apps around them."""
    found = [text for page in ('my', 'iphone') for text in loads_own_texts((DOCS / '_data' / f'{page}.yml').read_bytes())[code].values()]
    found += [text.replace('{app}', 'sing-box') for text in found]
    source = (ROOT / 'packaging/fresh_iphone.py').read_text(encoding='utf-8')
    labels = ast.literal_eval(re.search(r'(?ms)^_WORDS = (\{.*?^\})', source)[1])[code]
    others = dict(en='Groups|Mode|Sites|Start sing-box|Add to Home Screen|Open as Web App|Set VPN',
                  ru='Groups|Mode|Сайты|Start sing-box|На экран Домой|Открывать как веб-приложение|Настроить VPN')
    return found + [part for label in labels for part in (label, label.split(' · ')[0])] + others[code].split('|')


def meant(guide, part, line, pages):
    """The pages that a line can mean: the application for Android has words of its own for the same things."""
    if guide.startswith('openwrt-vpn'):
        app = ROOT / 'packaging/openwrt/luci-app-proxy-workbench'
        menu = app / 'files/usr/share/luci/menu.d/luci-app-proxy-workbench.json'
        title = json.loads(menu.read_text(encoding='utf-8'))['admin/services/proxy-workbench']['title']
        view = (app / 'htdocs/luci-static/resources/view/proxy-workbench/vpn.js').read_text(encoding='utf-8')
        labels = re.findall(r"_\('([^']+)'\)", view)
        if guide.endswith('.ru.md'):
            po = (app / 'po/ru/proxy-workbench.po').read_text(encoding='utf-8')
            translations = dict(re.findall(r'msgid "([^"]+)"\nmsgstr "([^"]+)"', po))
            labels = [translations.get(label, label) for label in labels]
        return [title, *labels]
    if guide.startswith(('extension', 'free-vpn-browser')):
        # The password of the gateway stands in the program.
        return [*extension('ru' if guide.endswith('.ru.md') else 'en'), pages['gateway.access']]
    if guide.startswith('iphone-telegram'):
        from proxy_workbench.integrations import telegram_bot
        code = 'ru' if guide.endswith('.ru.md') else 'en'
        words = json.loads((ROOT / 'packaging/telegram-bot/dialog.json').read_text(encoding='utf-8'))[code]
        newer = json.loads((ROOT / 'packaging/telegram-bot/copy.json').read_text(encoding='utf-8'))[code]
        update = loads_own_texts((DOCS / '_data/my.yml').read_bytes())[code]['refresh_again']
        external = ('Открыть в Safari', 'Добавить профиль') if code == 'ru' else ('Open in Safari', 'Add Profile')
        return [update, telegram_bot.WORDS[code].iphone, '1. ' + words['install'], '2. ' + words['add'], *external, *newer.values(),
                *(words[key] for key in ('add', 'country', 'all', 'share', 'help', 'qr'))]
    if guide.startswith('free-telegram-proxy'):
        page = (DOCS / 'pages' / guide.replace('free-', '').replace('.md', '.html')).read_text(encoding='utf-8')
        found = re.findall(r'<(?:a|button|strong)\b[^>]*>([^<{]+)', page)
        telegram = ('Данные и память|Настройки прокси|Прокси|Тип соединения|Использовать прокси' if '.ru.' in guide else
                    'Data and Storage|Proxy Settings|Proxy|Connection Type|Use Proxy').split('|')
        return [plain(text).strip(' ·') for text in found] + telegram + list(pages.values())
    if guide.startswith(('iphone-auto-switch', 'iphone-home-screen', 'iphone-without-computer')):
        code = 'ru' if guide.endswith('.ru.md') else 'en'
        return [plain(text) for text in iphone(code)] + list(pages.values())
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
        manual = (DOCS / f'program/manual.{code}.md').read_text(encoding='utf-8')
        yield 'manual', manual[manual.index('<a id="open"></a>'):manual.index('<a id="check"></a>')]
        readme = loads_yaml((ROOT / 'packaging' / 'readme' / f'{code}.yml').read_bytes())
        yield 'README', '\n'.join(text for key, text in readme.items() if '.step' in key)

    def test_github_shows_no_stars_around_bold_words(self):
        self.assertEqual(list(stars('按**“连接”**即可，**确定** 。')), ['**“连接”**'])
        for file in sorted(DOCS.glob('start/*.md')):
            found = [bold for line in file.read_text(encoding='utf-8').split('\n') for bold in stars(line)]
            self.assertEqual(found, [], file.name)

    def test_every_name_and_every_message_is_on_a_page(self):
        for code, pages in SHOWN.items():
            elsewhere = {name.strip() for name in ELSEWHERE[code].split('|')}
            for guide, text in self.texts(code):
                with self.subTest(language=code, guide=guide):
                    unknown, part = [], ''
                    for line in text.splitlines():
                        part = line if line.startswith('## ') else part
                        page = meant(guide, part, line, pages)
                        unknown += [name for name in named(line) if name not in page and name not in elsewhere]
                        unknown += [words for words in quoted(line) if words not in elsewhere and not any(words in whole for whole in page)]
                    self.assertEqual(unknown, [])


if __name__ == '__main__':
    unittest.main()
