"""Render README.md and its translations in docs/readme/ from the strings in this folder.

    python packaging/readme/build.py                    write the files
    python packaging/readme/build.py --check            fail when a file differs from its source
    python packaging/readme/build.py --check --strict   also fail when a translation is incomplete or older than the English
    python packaging/readme/build.py --missing          list the strings each language still needs or has to look at again
    python packaging/readme/build.py --translated de    the German strings follow the English of now: remember that

The same strings are the front page and the page of all functions of the website: they are
written to docs/_data/front.json with links that work there.

Each fact has one place: the version is in proxy_workbench/base/branding.py, links,
languages and downloads are in common.yml, text is in <language>.yml with en.yml
as the reference. A string that a language does not have yet appears in English.
translated.json keeps a fingerprint of the English sentence that each translation was made from.
"""
import argparse
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
from runpy import run_path
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging' / 'community')]
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.delivery.release_provenance import asset_names
from proxy_workbench.proxies.export.antidetect import FORMATS
from proxy_workbench.unblock.diagnosis.diagnose import ALLOWED_IN
from proxy_workbench.vpn.controller import PINNED_VERSION
from proxy_workbench.workspace.yaml import loads_own_texts
from report_form import countries


HERE = Path(__file__).resolve().parent
REPOSITORY = 'https://github.com/DavidVoitenko/proxy-workbench'
WEBSITE = 'https://proxyworkbench.com/'
BADGES = 'https://img.shields.io'
LIVE_RAW = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/'
LIVE_BADGES = LIVE_RAW + 'servers/'
LIVE_BRANCH = 'https://github.com/DavidVoitenko/proxy-workbench/tree/servers'
SITE = 'docs/_data/front.json'
SOURCES = 'translated.json'
SHOTS = 'docs/assets/screenshots/readme'
#: The large pictures of scenes.py, one folder for each language, and the signs of signs.py. Both scripts are in demo/.
ART = 'docs/assets/readme'
SIGNS = f'{ART}/signs'
STAR = f'{SIGNS}/star-light.svg'
#: Up to this width of the window the page takes the pictures made for a phone.
NARROW = '(max-width: 850px)'
DARK = '(prefers-color-scheme: dark)'
#: What people reported, written by packaging/community/where_it_works.py, and who has helped, by thanks.py.
WORKS, PEOPLE = 'works.json', 'people.json'
#: More rows than these make the page long. The rest is behind the link to all reports.
MAX_COUNTRIES = 12
#: The words of the button and of the four things that the app does after it is pressed.
APP_WORDS = {'connect': 'connect', 'disconnect': 'disconnect', 'off': 'face_off', 'network': 'step_network', 'server': 'ui_step_server',
             'site': 'ui_step_site', 'ready': 'ui_step_ready', 'on': 'health_connected'}
#: Strings of the README that the website has no place for or says in its own words.
README_ONLY = ('badge', 'links', 'live', 'button', 'measure', 'verify', 'star', 'table', 'system', 'unsigned',
               'download', 'developers', 'contributing', 'license', 'works', 'help', 'folders')
README_ONLY_KEYS = ('release.all',)
FIELD = re.compile(r'\{([^{}]*)\}')
LINK = re.compile(r'\]\(@([a-z0-9_]+)\)')
#: Per-key link target refinements without altering @link tokens in translated YAML files.
KEY_LINK_OVERRIDES = {
    ('limits.owner', 'start_connect'): 'start_connect_hide',
    ('fine.tray', 'start_connect'): 'tray',
    ('android.move', 'start_android'): 'start_android_move',
    ('android.double', 'start_android'): 'double',
    ('android.own', 'start_android'): 'start_ownproxy',
    ('android.site', 'start_android'): 'start_site',
    ('android.rotate', 'start_android'): 'start_android_expert',
    ('android.opens', 'start_android'): 'start_android_more',
    ('android.apps', 'start_android'): 'start_android_more',
    ('android.task', 'start_android'): 'start_android_more',
    ('android.pause', 'start_android'): 'start_android_more',
    ('android.autonet', 'start_android'): 'start_android_more',
    ('android.quiet', 'start_android'): 'start_android_more',
}
#: Feature lines that have no link in README YAML but link to a guide on the website (front.json).
FRONT_BOLD_LINKS = {
    'comfort.account': 'privacy',
    'comfort.languages': 'manual',
}
# All functions in two parts: for everybody, and for experienced people. The lines of a theme and their order come from en.yml.
EASY = ('vpn', 'find', 'android', 'iphone', 'ai', 'allowed', 'people', 'comfort')
EXPERT = ('ways', 'fine', 'proof', 'address', 'export', 'auto')
FEATURES = (*EASY, *EXPERT)
CHOICES = ('free', 'paid', 'own')
CHOICE_ROWS = ('price', 'sees', 'hides', 'good', 'never', 'begin')
#: The buttons under the first pictures: a file of the release or the name of a link.
BUTTONS = {'android': 'workbench-vpn-{version}-android-arm64.apk', 'iphone': '@iphone_setup', 'windows': 'proxy-workbench-{version}-windows-x64-setup.exe',
           'mac': '#download', 'linux': 'proxy-workbench-{version}-linux-x86_64.AppImage'}
BUTTONS['tv'] = '@start_androidtv'
BUTTON_ORDER = ('android', 'windows', 'mac', 'linux', 'iphone', 'tv')
#: The sign beside each closed part, and beside each way to connect and each system in the tables.
PART_SIGNS = {'vpn': 'monitor', 'find': 'layers', 'android': 'phone', 'iphone': 'iphone', 'ai': 'spark', 'allowed': 'gate', 'people': 'people',
              'comfort': 'toggle', 'ways': 'server', 'fine': 'sliders', 'proof': 'checks', 'address': 'fork', 'export': 'export', 'auto': 'prompt'}
GUIDE_SIGNS = {'open': 'globe', 'devices': 'monitor', 'home': 'laptop',
               'proxies': 'layers', 'people': 'gift', 'trouble': 'question', 'expert': 'sliders',
               'network': 'shield', 'data': 'code', 'clients': 'fork'}
#: The room behind the sign in the table about safety, in pixels, where the words of the other column are short.
WIDE_CELL = {'ar': 470, 'fa': 490, 'it': 470, 'zh-CN': 520}
CHOICE_SIGNS = {'free': 'person', 'paid': 'tag', 'own': 'server'}
SYSTEM_SIGNS = {'android': 'robot', 'iphone': 'iphone', 'windows': 'panes', 'mac_arm': 'laptop', 'mac_intel': 'laptop', 'linux': 'prompt', 'python': 'box'}
#: The end of the first sentence in every language of the page.
SENTENCE = re.compile(r'(?<=[.。।။۔])\s*(?=\S)')
#: A line of a language from right to left that begins with a Latin word, such as VPN.
LATIN_FIRST = re.compile(r'[^\w<]*[A-Za-z]')
#: GitHub does not close ** between a sign and a letter of these languages, so their bold words are written as HTML.
NO_SPACES = ('ja', 'zh-CN', 'fa', 'ar', 'hi', 'ko', 'ur', 'bn', 'my')
#: shields.io pulls the joined letters of these languages apart, so their badges have English words.
PLAIN_BADGES = ('ar', 'bn', 'fa', 'hi', 'my', 'ur')
SCRIPT = """```sh
# {one}
curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'

# {five}
proxy-workbench run --url https://example.com/ --check-as-collected --want 5 --cancel-on-goal
```"""
HASH_COMMANDS = """Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`"""
#: The thin northern light between the parts of the page.
RULE = (f'<picture><source media="{DARK}" srcset="{SIGNS}/rule-dark.svg"><img src="{SIGNS}/rule-light.svg" width="100%" alt=""></picture>')
# GitHub draws it in the light and in the dark theme.
DRAWING = """```mermaid
flowchart LR
  P["Web page<br>frontend/"] --> S["Local service<br>proxy_workbench/"]
  S --> D[("SQLite")]
  S --> L["Public lists"] --> C["Check on your sites"]
  S --> G["One address<br>127.0.0.1:8899"]
  S --> M["Mihomo"] --> I(("Internet"))
  A["Android app<br>native/android-vpn/"] --> I
```"""
# The MCP registry looks for this name in the package description.
MCP_NAME = '<!-- mcp-name: io.github.DavidVoitenko/proxy-workbench -->'
MCP_BADGE = ('[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/'
             'github-davidvoitenko-proxy-workbench-5317a722/badge.svg)]'
             '(https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)')


def load(name, folder=HERE):
    pairs = []

    def unique(items):
        keys = [key for key, _ in items]
        pairs.extend(sorted({key for key in keys if keys.count(key) > 1}))
        return dict(items)

    data = loads_own_texts((folder / name).read_bytes(), object_pairs_hook=unique)
    if pairs:
        raise ValueError(f'{name}: repeated {", ".join(pairs)}')
    return data


def readme_name(code):
    return 'README.md' if code == 'en' else f'docs/readme/README.{code}.md'


def dots_from_the_right(text):
    """Two Latin names with a dot between them stand from right to left as well, except in code and in the list of languages."""
    parts = re.split(r'(<div dir="ltr">.*?</div>|<p [^>]*dir="ltr">.*?</p>)', text, flags=re.S)
    return ''.join(part if at % 2 else part.replace(' · ', ' ·\u200f ').replace('&nbsp;·&nbsp;', '&nbsp;·\u200f&nbsp;')
                   for at, part in enumerate(parts))


def near(text, code):
    """The page with addresses as seen from its own folder. They are written as seen from the root."""
    folder = Path(readme_name(code)).parent

    def one(match):
        path = match[2]
        return match[0] if path[0] == '#' or '://' in path else match[1] + os.path.relpath(path, folder).replace(os.sep, '/') + match[3]
    return re.sub(r'(\]\(|(?:href|src|srcset)=")([^)"\s]+)([)"])', one, text)


def problems(code, own, english, links):
    """What makes a language file unusable. A missing string is not a problem."""
    found = [f'{key}: not in en.yml' for key in own if key not in english]
    for key, text in own.items():
        if not isinstance(text, str) or not text.strip():
            found.append(f'{key}: empty')
        elif key in english:
            for pattern in (FIELD, LINK):
                if set(pattern.findall(text)) != set(pattern.findall(english[key])):
                    found.append(f'{key}: other placeholders or links than in en.yml')
            found.extend(f'{key}: no link @{name} in common.yml' for name in LINK.findall(text) if name not in links)
    return [f'{code}.yml: {line}' for line in found]


@lru_cache
def facts():
    """The numbers of the page, each from the place that decides it."""
    lists = json.loads((ROOT / 'proxy_workbench' / 'source-catalog.json').read_text(encoding='utf-8'))['sources']
    tests = sum(path.read_text(encoding='utf-8').count('\n    def test_') for path in (ROOT / 'tests').rglob('test_*.py'))
    # Apply the same exclusions as the list linked from the README.
    catalog = run_path(str(HERE.parent / 'functions/build.py'))
    areas = catalog['load'](catalog['HERE'])
    languages = run_path(str(HERE.parent / 'locale_coverage.py'))['language_statuses']()
    android = ROOT / 'native/android-vpn/res'
    return dict(sources=sum(item['enabled_by_default'] for item in lists), quick=sum('quick' in item['sets'] for item in lists),
                desktop=len(languages), android=sum(1 for _ in android.glob('values*/strings.xml')),
                functions=sum(len(areas[area]) for area in catalog['AREAS']), countries=len(ALLOWED_IN), formats=len(FORMATS),
                tests=f'{tests // 1000}\u00a0000', core=PINNED_VERSION)


def translated(path, code):
    """The page of this language when it exists, else the default one."""
    name, mark, anchor = path.partition('#')
    own = f'{name[:-3]}.{code}.md'
    return own + mark + anchor if name.endswith('.md') and '://' not in name and (ROOT / own).is_file() else path


def page_address(name):
    """The address of docs/<folder>/<name>.md on the website. Only docs/start/ is a folder there too, see docs/_config.yml."""
    folder, _, page = name[5:-3].rpartition('/')
    return ('start/' if folder == 'start' else '') + page + '.html'


@lru_cache
def on_the_website(path):
    """GitHub draws the head of a page of the website as a table above its text. Such a page is read on the website."""
    name, mark, anchor = path.partition('#')
    file = ROOT / name
    if name.startswith('docs/') and name.endswith('.md') and file.is_file() and file.read_text(encoding='utf-8').startswith('---'):
        return WEBSITE + page_address(name) + mark + anchor
    return path


def reader(code, own, english, common, version=PRODUCT_VERSION, mark_prefix='docs/'):
    """For one language: the address of a link, a finished string, and the same with a mark after links to English pages."""
    values = dict(version=version, **facts())

    def link(name):
        choice = common['links'][name]
        return on_the_website(choice.get(code) or translated(choice['default'], code)).replace('{version}', version)

    def foreign(name):
        choice = common['links'][name]
        return (code != 'en' and code not in choice and choice['default'].startswith(mark_prefix)
                and translated(choice['default'], code) == choice['default'])

    def t(key, mark=''):
        def swap(match):
            name = KEY_LINK_OVERRIDES.get((key, match[1]), match[1])
            return f']({link(name)}){mark if foreign(name) else ""}'

        text = LINK.sub(swap, own.get(key, english[key]))
        return FIELD.sub(lambda match: str(values[match[1]]), text)

    return link, t


def soft(code, row):
    """Soft hyphens between the syllables of long words in a table. The words of these languages grow at their end, and three
    columns do not fit the page of a phone otherwise. Nobody sees a hyphen where the line has room."""
    if code not in ('uz', 'kk', 'az'):
        return row
    vowels = 'aeiouöüıəаәеёиоөуұүыіэюя'
    cut = re.compile(rf'(?<=[^\W\d_]{{3}})(?=[^\W\d_{vowels}][ʻʼ‘’]?[{vowels}][^\W\d_])', re.I)
    outside = re.compile(r'\]\([^)]*\)|<[^>]*>|`[^`]*`|[^\W\d_][\w‘’ʻʼ]{8,}')
    return outside.sub(lambda found: found[0] if found[0][0] in ']<`' else cut.sub('\u00ad', found[0]), row)


def lines(part, english):
    """The keys of a part of the page in the order of en.yml, without its title and its closing note."""
    return [key for key in english if key.startswith(part + '.') and key not in (f'{part}.title', f'{part}.note', 'help.public')]


def made(file, version):
    """Whether a release of this version has the file. `since` names the first one with it."""
    numbers = [re.match(r'(\d+)\.(\d+)\.(\d+)', text).groups() for text in (file.get('since', '0.0.0'), version)]
    first, this = (tuple(map(int, found)) for found in numbers)
    return first <= this


def site_address(path, code):
    """Where a link of the README leads on the website. A file outside docs/ stays on GitHub."""
    if path.startswith(WEBSITE) and path != WEBSITE:
        return path[len(WEBSITE):]
    name, mark, anchor = path.partition('#')
    if '://' in name:
        return path
    if name.startswith('docs/') and name.endswith('.md'):
        return page_address(name) + mark + anchor
    return f'{REPOSITORY}/blob/main/{path}'


def function_name(text):
    """[name, address or empty] of a line such as **[Country](start/connect.html).** The fastest one."""
    # Right to left, and where ** would not work beside a letter, the bold words stand between tags.
    bold = next(filter(None, re.search(r'\*\*(.+?)\*\*|<b>(.+?)</b>', text).groups()))
    link = re.match(r'\[([^\]]+)\]\(([^)]+)\)', bold)
    return [link[1], link[2]] if link else [bold.rstrip(' ,.:。、，'), '']


def news(text):
    """[name, address, the rest, whether the page is only in English] of a line such as **[Pause](start/connect.html#pause).** Five minutes."""
    return [*function_name(text), re.sub(r'^\u200f?(?:\*\*.+?\*\*|<b>.+?</b>)(?:<sup>EN</sup>)?[.。।۔]?\s*', '', text), '<sup>EN</sup>' in text]


def app_words(code):
    """What the app itself says on a phone, for the button on the front page of the website."""
    folder = ROOT / 'native/android-vpn/res' / ('values' if code == 'en' else 'values-' + {'zh-CN': 'zh', 'id': 'in'}.get(code, code))
    found = {name: words for path in sorted(folder.glob('*.xml')) for name, words in re.findall(r'<string name="(\w+)">([^<]+)</string>', path.read_text(encoding='utf-8'))}
    return {key: found[name].replace("\\'", "'").replace('\\"', '"') for key, name in APP_WORDS.items()}


def wish(text):
    """[title, links] of a line such as **Trouble:** [it does not work](...) · [a site does not open](...)"""
    title, links = re.split(r'\s*[:：]\s*', text.replace('**', ''), maxsplit=1)
    # A label such as "iPhone · Set up without a computer" can contain a dot too.
    return [title, re.split(r' · (?=\[)', links)]


def tied(text):
    """The headline, its first sentence: a short word such as "and" goes to the next line with the word after it."""
    first, *more = SENTENCE.split(text, maxsplit=1)
    held = re.sub(r'(?<= )([^\W\d_]{1,3}) ', lambda match: match[0] if match[1] != match[1].lower() else f'{match[1]}\u00a0', first)
    held = held.replace('ပရောက်စီ', 'ပ\u2060ရောက်စီ')      # browsers do not know this word and break it after the first letter
    return text.replace(first, held, 1)


def front(common, texts, version=PRODUCT_VERSION):
    """Everything the website takes from the README, as one JSON file for all languages."""
    english = texts['en']
    keys = [key for key in english if key.partition('.')[0] not in README_ONLY and key not in README_ONLY_KEYS]
    pages = {}
    for code, own in texts.items():
        link, t = reader(code, own, english, common, version)
        page = {key: re.sub(r'\]\(([^)]+)\)', lambda match: f']({site_address(match[1], code)})', t(key, '<sup>EN</sup>')).replace('\u00ad', '').replace('&shy;', '')
                for key in keys}         # soft hyphens are for the narrow tables on GitHub
        for key, target in FRONT_BOLD_LINKS.items():
            if key in page and '](' not in page[key]:
                url = site_address(link(target), code)
                mark = '<sup>EN</sup>' if (code != 'en' and code not in common['links'][target] and common['links'][target]['default'].startswith('docs/start/') and translated(common['links'][target]['default'], code) == common['links'][target]['default']) else ''
                page[key] = re.sub(r'\*\*(.+?)([,.:。、，]?)\*\*', lambda m: f'**[{m[1]}]({url}){mark}{m[2]}**', page[key], count=1)
        pages[code] = page
        pages[code]['intro.line'] = tied(pages[code]['intro.line'])
    # The front page names every function in a word or two: the bold words of its line.
    names = {code: {key: function_name(page[key]) for part in FEATURES for key in lines(part, english)}
             for code, page in pages.items()}
    parts = [{'id': part, 'lines': lines(part, english), 'note': f'{part}.note' in english, 'expert': part in EXPERT} for part in FEATURES]
    wishes = {code: {name: wish(page[f'guides.{name}']) for name in GUIDE_SIGNS} for code, page in pages.items()}
    # What is new in this version, the most useful first.
    fresh = {code: [news(page[key]) for key in lines('new', english)] for code, page in pages.items()}
    data = {'parts': parts, 'news': fresh, 'wishes': wishes, 'limits': lines('limits', english), 'choices': CHOICES, 'rows': CHOICE_ROWS, 'names': names, 'app': {code: app_words(code) for code in texts}, 'texts': pages}
    return json.dumps(data, ensure_ascii=False, indent=1) + '\n'


def render(code, own, english, common, version=PRODUCT_VERSION, assets=None, community=None):
    assets = asset_names('v' + version) if assets is None else assets
    download = f'{REPOSITORY}/releases/download/v{version}/'
    link, plain = reader(code, own, english, common, version)
    is_rtl = next(item for item in common['languages'] if item['code'] == code).get('dir') == 'rtl'
    latin = ' dir="ltr"' if is_rtl else ''        # Python 3.11 takes no backslash between the braces

    def ltr(text):
        return f'<div dir="ltr">\n\n{text}\n\n</div>' if is_rtl else text

    def bold(text):
        return f'<b>{text}</b>' if code in NO_SPACES else f'**{text}**'

    def t(key):
        """A string of the README: a link to a page only in English is marked, and bold words are safe on GitHub."""
        text = plain(key, '<sup>EN</sup>')
        if is_rtl and LATIN_FIRST.match(text):       # GitHub takes the direction of a line from its first letter.
            text = '\u200f' + text
        return re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text) if code in NO_SPACES and key in own else text

    def items(part):
        note = [t(f'{part}.note')] if f'{part}.note' in english else []
        # On the page itself the link is enough, the website needs the bold words as names.
        return ['\n'.join('- ' + re.sub(r'(\*\*|<b>)(.+?)(\*\*|</b>)', r'\2', t(name), count=1) for name in lines(part, english)), *note]

    def shot(name):
        own_picture = f'{SHOTS}/{name}.{code}.webp'
        return own_picture if (ROOT / own_picture).is_file() else f'{SHOTS}/{name}.webp'

    def drawn(name):
        """Use the English scene if this language has no local capture."""
        own_picture = f'{ART}/{code}/{name}.webp'
        return own_picture if (ROOT / own_picture).is_file() else f'{ART}/en/{name}.webp'

    def source(media, address, width=''):
        size = f' width="{width}"' if width else ''
        return f'<source media="{media}" srcset="{address}"{size}>'

    def scene(name, words, target, narrow_width='', wide_width='100%'):
        """One picture of the series: a wide one and one for a phone, both in the light and in the dark."""
        wide_size = wide_width if wide_width != '100%' else ''
        return (f'<a href="{target}"><picture>{source(f"{NARROW} and {DARK}", drawn(f"{name}-narrow-dark"), narrow_width)}'
                f'{source(NARROW, drawn(f"{name}-narrow-light"), narrow_width)}{source(DARK, drawn(f"{name}-dark"), wide_size)}'
                f'<img src="{drawn(f"{name}-light")}" alt="{words}" width="{wide_width}"></picture></a>')

    def steps_of_the_phone(words, target):
        """Three screens beside each other. A page on a phone shows them one after another, as a film: it moves only for those who like that."""
        return (f'<a href="{target}"><picture>{source(f"{NARROW} and (prefers-reduced-motion: reduce)", shot("android-on"), 210)}'
                f'{source(NARROW, shot("android-film"), 210)}<img src="{drawn("vpn")}" alt="{words}" width="100%"></picture></a>')

    def sign(name, size=20, words='', more=' align="absmiddle"'):
        return (f'<picture>{source(DARK, f"{SIGNS}/{name}-dark.svg")}'
                f'<img src="{SIGNS}/{name}-light.svg" width="{size}" alt="{words}"{more}></picture>')

    def chapter(anchor, name, title):
        """A large sign and the title below it. The air above is a part of the sign."""
        return (f'<a id="{anchor}"></a>\n\n' if anchor else '') + f'<h2>{sign(f"chapter-{name}", 48, more="")}<br>{title}</h2>'

    def wide_sign(name, width=0):
        """The first line of a cell: the sign at its beginning, and empty room behind it that spreads the table over the page.
        A browser makes this room smaller when the window is narrow."""
        side = '-rtl' if is_rtl else ''
        return (f'<picture>{source(DARK, f"{SIGNS}/wide-{name}{side}-dark.svg")}'
                f'<img src="{SIGNS}/wide-{name}{side}-light.svg" width="{width or WIDE_CELL.get(code, 420)}" height="26" alt=""></picture>')

    def badge(name, address, target):
        return f'<a href="{target}"><img src="{BADGES}/{address}" alt="{t(f"badge.{name}")}" height="20"></a>'

    def button(name, place):
        """Six tiles in one row, on a phone three and three. The widths leave room for the spaces between them."""
        target = link(place[1:]) if place[0] == '@' else place if place[0] == '#' else download + asset(place)
        words, light, dark = plain('can.television' if name == 'tv' else f'button.{name}'), *(f'{SIGNS}/get-{name}-{theme}.svg' for theme in ('light', 'dark'))
        return (f'<a href="{target}"><picture>{source(f"{NARROW} and {DARK}", dark, "31.4%")}{source(NARROW, light, "31.4%")}'
                f'{source(f"(max-width: 1279px) and {DARK}", dark, "15.4%")}{source("(max-width: 1279px)", light, "15.4%")}'
                f'{source(DARK, dark, "16.2%")}<img src="{light}" alt="{words}" width="16.2%"></picture></a>')

    def asset(name):
        name = name.format(version=version)
        if name not in assets:
            raise ValueError(f'release v{version} has no file {name}')
        return name

    def steps(name):
        return '\n'.join(f'{number}. {t(f"{name}.step{number}")}' for number in (1, 2, 3))

    def closed(name, title, *parts, count=0):
        """A long part of the page, closed until somebody wants it: its sign, its name and how many functions it has."""
        return '\n\n'.join([f'<details>\n<summary>{sign(name)}&nbsp; <b>{title}</b>{count and f"&nbsp;·&nbsp;{count}" or ""}</summary>', *parts, '</details>'])

    def fold(part):
        # Whoever reads about the iPhone finds the bot that sets it up step by step.
        more = [f'[{t("links.bot")}]({link("bot")})'] if part == 'iphone' else []
        return closed(PART_SIGNS[part], t(f'{part}.title'), *items(part), *more, count=len(lines(part, english)))

    def guide(name):
        """The guides for one wish, one below the other."""
        title, links = wish(re.sub(r'</?b>', '', t(f'guides.{name}')))
        return closed(GUIDE_SIGNS[name], title, '\n'.join(f'- {item}' for item in links))

    def works():
        """What the app can do and where, one short line each. Small words over the marks: with large ones a phone cuts the last column."""
        return table([t('can.title'), *(f'<sub>{t(f"can.{place}")}</sub>' for place in ('computer', 'phone'))],
                     [[t(f'can.{name}'), *('✓' if place in places.split() else '–' for place in ('computer', 'phone'))]
                      for name, places in common['can'].items() if places != 'later'], marks=True)

    def cell(file):
        label = t(file['text']) if 'text' in file else file['label']
        if 'link' in file:
            return f'[{label}]({link(file["link"])})'
        if 'name' not in file:        # The words have their link inside, with the mark of an English page.
            return label
        return f'[{label}]({download}{asset(file["name"])})'

    def table(head, rows, marks=False):
        line = ['---', *[':---:' if marks else '---'] * (len(head) - 1)]
        return '\n'.join(soft(code, '| ' + ' | '.join(row) + ' |') for row in (head, line, *rows))

    community = {name: json.loads((HERE / name).read_text(encoding='utf-8')) for name in (WORKS, PEOPLE)} if community is None else community

    def where():
        """What people wrote about their networks, or the plain truth that nobody has written yet."""
        rows, ask = community[WORKS]['rows'][:MAX_COUNTRIES], f'{t("works.link")} {t("help.public")}'
        if not rows:
            return [t('works.none'), ask]
        names = countries() if code == 'ru' else {}
        shares = [[' / '.join(map(str, row[place])) if row.get(place) else '' for place in ('mobile', 'home')] for row in rows]
        return [t('works.text'),
                table([t(f'works.{name}') for name in ('country', 'mobile', 'home', 'way')],
                      [[names.get(row['country'], row['country']), *share, t(f'works.way.{row["way"]}') if row.get('way') else '']
                       for row, share in zip(rows, shares)]),
                f'{ask} [{t("works.all")}]({link("reports")}) · {community[WORKS]["updated"]}']

    def faces():
        """Everybody who has helped, with the picture of the profile. Served by GitHub, not by a third party."""
        return ' '.join(f'<a href="https://github.com/{person["login"]}"><img src="https://avatars.githubusercontent.com/u/'
                         f'{person["id"]}?s=96&amp;v=4" alt="{person["login"]}" title="{person["login"]}" width="35" height="35"></a>'
                         for person in community[PEOPLE]['people'])

    sep = '\u00a0·\u200f ' if is_rtl else '\u00a0· '

    def nowrap(label):
        if len(label) > 42:
            return label
        return label.replace(' ', '\u00a0').replace('-', '\u2011')

    def tidy_links(text):
        """Keep short link labels together on one line and keep middle dots off the start of a wrapped line."""
        text = re.sub(r'\[([^\]]+)\](?=\()', lambda m: f'[{nowrap(m[1])}]', text)
        return text.replace(' · ', sep)

    def one_line():
        """The site, the iPhone page, the bot that sets things up, the channel with the news and the videos: one line."""
        prefix = '\u200f' if is_rtl else ''
        return prefix + sep.join([
            f'[{nowrap("Proxy Workbench")}]({link("site")})',
            f'[iPhone]({link("iphone_setup")})',
            f'[{nowrap(t("links.bot"))}]({link("bot")})',
            f'[{nowrap(t("links.channel"))}]({link("channel")})',
            *(f'[{name}]({link(name.lower())})' for name in ('YouTube', 'TikTok', 'Instagram')),
        ])

    names = {item['code']: item['name'] for item in common['languages']}
    others = [other for other in names if other not in (code, 'en' if code != 'en' else 'ru')]
    second = 'en' if code != 'en' else 'ru'
    languages = '\u00a0· '.join(f'<b>{name}</b>' if other == code else f'<a href="{readme_name(other)}">{name}</a>' for other, name in names.items())
    summary_prefix = '\u200f' if is_rtl else ''
    plus = f'\u200e+{len(others)}' if is_rtl else f'+{len(others)}'
    language_line = (f'<details>\n<summary>{sign("globe", 18)} {summary_prefix}{names[code]}{sep}{names[second]}{sep}{plus}</summary>\n<br>\n\n'
                     f'<p align="center"{latin}>{languages}</p>\n\n</details>')
    label = {name: quote(english[f'badge.{name}'] if code in PLAIN_BADGES else t(f'badge.{name}')) for name in ('version', 'downloads', 'license')}
    project = REPOSITORY.removeprefix('https://github.com/')
    badges = ' '.join([
        badge('version', f'github/v/release/{project}?label={label["version"]}&color=0f9d6b', '#download'),
        badge('downloads', f'github/downloads/{project}/total?label={label["downloads"]}&color=0f9d6b', '#download'),
        badge('license', f'static/v1?label={label["license"]}&message={quote("AGPL-3.0 · GPL-3.0")}&color=0f9d6b', '#license')]).replace('&', '&amp;')
    live_suffix = '.ru.svg' if code == 'ru' else '.svg'
    live_url = link('live_servers')
    live_badges = ' '.join([
        f'<a href="{live_url}"><img src="{LIVE_BADGES}badge{live_suffix}" alt="{t("live.badge_servers")}" height="20"></a>',
        f'<a href="{live_url}"><img src="{LIVE_BADGES}countries{live_suffix}" alt="{t("live.badge_countries")}" height="20"></a>',
        f'<a href="{live_url}"><img src="{LIVE_BADGES}checked{live_suffix}" alt="{t("live.badge_checked")}" height="20"></a>',
    ])
    promise, *more = SENTENCE.split(tied(t('intro.line')), maxsplit=1)
    *facts_of_it, last = SENTENCE.split(t('intro.check'))

    def name_of(key):
        """Only the name of a function with its link."""
        name, address = function_name(t(key))
        return f'[{name}]({address})' + ('<sup>EN</sup>' if '<sup>EN</sup>' in t(key) else '')

    def way_on(key, target):
        return bold(f'[{t(key)}]({link(target)})')

    def cell_text(key):
        """A string in a cell that is wide enough for whole words."""
        return t(key).replace('&shy;', '').replace('\u00ad', '')

    def after_colon(text):
        """The words after a colon begin small, but not in German and not in an abbreviation."""
        return text if code == 'de' or text[1:2].isupper() else text[0].lower() + text[1:]

    ways = [[f'{wide_sign(CHOICE_SIGNS[name])}<br>{bold(cell_text(f"choice.{name}"))}<br><sub>{cell_text(f"choice.{name}.price")}</sub>',
             f'{cell_text(f"choice.{name}.good")}<br>{bold(t("choice.row.never") + ":")} {cell_text(f"choice.{name}.never")}<br>'
             f'<sub>{t("choice.row.sees")}: {after_colon(cell_text(f"choice.{name}.sees"))}</sub>'] for name in CHOICES]
    # What stands in brackets after the name of a system is a detail: smaller, below the name.
    systems = [[f'{sign(SYSTEM_SIGNS[row["system"].partition(".")[2]])}&nbsp; ' + re.sub(r'\s*[(（]([^()（）]+)[)）]$', r'<br><sub>\1</sub>', t(row['system'])), ' · '.join(cell(file) for file in row['files'] if made(file, version))]
               for row in common['downloads']]
    blocks = [
        f'<!-- Generated. Edit packaging/readme/{code}.yml and run python packaging/readme/build.py -->',
        # The first screen: the app itself, what it is, the files.
        f'<div align="center">\n\n{language_line}',
        scene('hero', plain('open.alt'), link('demo'), narrow_width='44%', wide_width='62%'),
        f'<h1>{promise.rstrip(".。।။۔")}</h1>',
        '<br>'.join([bold(t('can.button')), ' '.join([*more, *facts_of_it, last])]),
        ' '.join(button(name, BUTTONS[name]) for name in BUTTON_ORDER),
        one_line(),
        f'<sub>{t("top.files")}<br>Android: [{t("asset.howto")}]({link("start_android")})</sub>',
        tidy_links(t('top.jump')), '</div>',
        f'<table><tr><td>\n\n{wide_sign("lock", 1200)}<br>{t("intro.free")}\n\n</td></tr></table>',
        f'{bold(t("release.title"))}<br>{tidy_links(" · ".join([*map(name_of, lines("new", english)), t("release.all")]))}',

        # Two roads of three steps. Whoever knows nothing about networks needs nothing below the files.
        chapter('free-vpn', 'power', t('open.heading')), t('intro.vpn'),
        f'<p align="center">{steps_of_the_phone(plain("phone.alt_film"), link("start_android"))}</p>',
        steps('open'), f'{way_on("open.link", "start_connect")}<br><sub>{t("top.phone")} {t("phone.film")}.</sub>',

        chapter('free-proxies', 'layers', t('proxies.heading')), t('intro.proxies'), scene('proxies', plain('proxies.alt'), link('start_find')),
        steps('proxies'), f'{way_on("proxies.link", "start_find")}<br><sub>{t("top.sample")}</sub>', f'{t("proxies.fast")}<br>{t("proxies.phone")}',
        f'{sign("pulse")}&nbsp; {t("live.label")} [{t("live.page")}]({live_url}) · [{t("live.branch")}]({LIVE_BRANCH}) · '
        f'[{t("live.servers")}]({LIVE_RAW}fresh.txt) · [{t("live.proxies")}]({LIVE_RAW}proxies.txt)', live_badges,

        # Everything about safety in one place: a small table, the one surprise, the rest closed.
        chapter('know', 'shield', t('limits.title')), table([t('choice.what'), t('choice.row.good')], ways), t('limits.owner'),
        closed('question', t('more.limits'), '\n'.join(f'- {t(name)}' for name in lines('limits', english) if name != 'limits.owner'),
               f'{t("privacy.local")} {t("privacy.others")}'),
        closed('checks', t('verify.title'), '\n'.join(f'- {t(name)}' for name in lines('verify', english)), t('download.component')),
        t('privacy.terms'),

        chapter('download', 'download', t('download.title')),
        # The way to check a file stands before the table of the files.
        '<a id="check-the-file"></a>', closed('unsigned', t('unsigned.title'),
                                              ' '.join(t(f'unsigned.{name}') for name in ('warning', 'compare', 'stop', 'meaning')),
                                              t('unsigned.file'), ltr(HASH_COMMANDS), f'{t("unsigned.link")}. {t("unsigned.mac")} {t("unsigned.update")}'),
        table([t('table.system'), t('table.download')], systems),
        f'{t("iphone.free")}<br>{t("iphone.builtin")}<br>[{t("links.bot")}]({link("bot")})<br>{t("iphone.note")}',
        ' · '.join([f'[{t("asset.all")}]({REPOSITORY}/releases/tag/v{version})', f'[SHA256SUMS]({link("sums")})',
                    f'[{t("asset.source")}]({download}proxy-workbench-v{version}.tar.gz)']),
        # Asked once, after everything a beginner needs.
        f'{sign("star")}&nbsp; {t("star.give")}<br>{t("download.pass")}',

        # Below this line stands everything, first for everybody, then for experienced people.
        f'<p align="center">{RULE}</p>', chapter('everything', 'grid', t('features.title')),
        scene('more', ', '.join(plain(f'can.{name}') for name in ('opens', 'country', 'speed')), link('features')) + f'<br><sub>{t("top.short")}</sub>',
        closed('grid', t('easy.title'), works(), count=sum(places != 'later' for places in common['can'].values())), *map(fold, EASY),

        chapter('experts', 'sliders', t('expert.title')), t('expert.text'), *map(fold, EXPERT),
        closed('question', t('better.title'), t('better.text'),
               table(['', t('better.list'), t('better.app')], [[bold(t(f'better.{row}')), t(f'better.{row}.list'), t(f'better.{row}.app')] for row in ('when', 'where', 'what', 'dead')]),
               t('better.last'), bold(t('measure.title')), '\n'.join(f'- {t(f"measure.{name}")}' for name in ('always', 'button', 'country', 'advanced'))),
        closed('code', t('script.title'), ltr(SCRIPT.format(one=t('script.one'), five=t('script.five'))), t('script.more')),
        t('more.all'),

        chapter('guides', 'compass', t('guides.title')), t('guides.text'), *map(guide, GUIDE_SIGNS),
        *(() if community[WORKS]['rows'] else ('<a id="where-it-works"></a>', closed('pulse', t('works.title'), *where()))), t('guides.line'),

        f'<p align="center">{RULE}</p>',
        *([chapter('where-it-works', 'pulse', t('works.title')), *where()] if community[WORKS]['rows'] else ()),
        chapter('help', 'heart', t('help.title')), '\n'.join(f'- {t(name)}' for name in lines('help', english)),
        t('contributing.text'), t('contributing.thanks'), faces(),

        chapter('', 'code', t('developers.title')), t('developers.how'), t('developers.text'),
        closed('folder', t('folders.title'), ltr(DRAWING), '\n'.join(f'- [`{name[8:]}`]({name[8:]}): {t(name)}' for name in lines('folders', english))),
        chapter('license', 'paper', t('license.title')), t('license.text') + ' · ' + t('license.more'), f'{badges} {MCP_BADGE}',
        one_line(),
    ]
    if any('<sup>EN</sup>' in block for block in blocks):
        blocks.insert(blocks.index(t('guides.line')), t('guides.english'))
    if is_rtl:
        blocks = [blocks[0], '<div dir="rtl">', *blocks[1:], '</div>']
    if code == 'en':
        blocks.append(MCP_NAME)
    text = near('\n\n'.join(blocks) + '\n', code)
    return dots_from_the_right(text) if is_rtl else text


def catalog(folder=HERE):
    """Shared facts and the strings of every language, checked against English."""
    common = load('common.yml', folder)
    texts = {item['code']: load(item['code'] + '.yml', folder) for item in common['languages']}
    found = [line for code, own in texts.items() for line in problems(code, own, texts['en'], common['links'])]
    if found:
        raise ValueError('\n'.join(found))
    return common, texts


def missing(texts):
    return {code: [key for key in texts['en'] if key not in own] for code, own in texts.items()}


def fingerprint(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()[:8]


def outdated(texts, sources):
    """The strings whose English was changed after they were translated. Russian is written together with English."""
    return {code: [key for key in own if sources.get(code, {}).get(key) != fingerprint(texts['en'][key])]
            for code, own in texts.items() if code not in ('en', 'ru')}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true', help='compare the files and write nothing')
    parser.add_argument('--strict', action='store_true', help='fail when a translation is incomplete')
    parser.add_argument('--missing', action='store_true', help='list the missing and the outdated strings and stop')
    parser.add_argument('--translated', nargs='+', metavar='CODE', help='remember that these languages follow the English of now')
    args = parser.parse_args(argv)
    try:
        common, texts = catalog()
        sources = json.loads((HERE / SOURCES).read_text(encoding='utf-8'))
        if args.translated:
            for code in args.translated:
                sources[code] = {key: fingerprint(texts['en'][key]) for key in texts['en'] if key in texts[code]}
            (HERE / SOURCES).write_text(json.dumps(sources, indent=0, sort_keys=True) + '\n', encoding='utf-8', newline='\n')
        pages = {readme_name(code): render(code, own, texts['en'], common) for code, own in texts.items()}
        pages[SITE] = front(common, texts)
    except (KeyError, OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    gaps, old = ({code: keys for code, keys in found.items() if keys} for found in (missing(texts), outdated(texts, sources)))
    if args.missing:
        for title, found in (('missing', gaps), ('older than the English', old)):
            for code, keys in found.items():
                print(f'{code}.yml, {title}: {len(keys)} of {len(texts["en"])}', *keys, sep='\n  ')
        return 1 if (gaps or old) and args.strict else 0
    stale = [name for name, text in pages.items()
             if not (ROOT / name).is_file() or (ROOT / name).read_text(encoding='utf-8') != text]
    if not args.check:
        for name in stale:
            (ROOT / name).parent.mkdir(exist_ok=True)
            (ROOT / name).write_text(pages[name], encoding='utf-8', newline='\n')
        print(f'Written: {", ".join(stale) or "nothing, all files are current"}')
    elif stale:
        print(f'Run python packaging/readme/build.py: {", ".join(stale)}', file=sys.stderr)
    if gaps:
        print('Incomplete:', ', '.join(f'{code} {len(keys)}' for code, keys in gaps.items()))
    if old:
        print('Older than the English:', ', '.join(f'{code} {len(keys)}' for code, keys in old.items()))
    return 1 if (args.check and stale) or (args.strict and (gaps or old)) else 0


if __name__ == '__main__':
    raise SystemExit(main())
