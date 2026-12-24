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
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging' / 'community')]
from proxy_workbench.base.branding import PRODUCT_VERSION
from proxy_workbench.delivery.release_provenance import asset_names
from proxy_workbench.vpn.controller import PINNED_VERSION
from proxy_workbench.workspace.yaml import loads_own_texts
from report_form import countries


HERE = Path(__file__).resolve().parent
REPOSITORY = 'https://github.com/DavidVoitenko/proxy-workbench'
WEBSITE = 'https://davidvoitenko.github.io/proxy-workbench/'
BADGES = 'https://img.shields.io'
LIVE_RAW = 'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/'
LIVE_BADGES = LIVE_RAW + 'servers/'
LIVE_BRANCH = 'https://github.com/DavidVoitenko/proxy-workbench/tree/servers'
SITE = 'docs/_data/front.json'
SOURCES = 'translated.json'
SHOTS = 'docs/assets/screenshots/readme'
STAR = 'docs/assets/buttons/star.svg'
#: What people reported, written by packaging/community/where_it_works.py, and who has helped, by thanks.py.
WORKS, PEOPLE = 'works.json', 'people.json'
#: More rows than these make the page long. The rest is behind the link to all reports.
MAX_COUNTRIES = 12
#: Strings of the README that the website has no place for or says in its own words.
README_ONLY = ('top', 'badge', 'live', 'button', 'can', 'better', 'measure', 'script', 'verify', 'star', 'more', 'table', 'system', 'asset', 'unsigned',
               'download', 'developers', 'contributing', 'license', 'works', 'help', 'folders')
FIELD = re.compile(r'\{([^{}]*)\}')
LINK = re.compile(r'\]\(@([a-z0-9_]+)\)')
# All functions in two parts: for everybody, and for experienced people. The lines of a theme and their order come from en.yml.
EASY = ('vpn', 'find', 'android', 'iphone', 'ai', 'allowed', 'people', 'comfort')
EXPERT = ('ways', 'fine', 'proof', 'address', 'export', 'auto')
FEATURES = (*EASY, *EXPERT)
CHOICES = ('free', 'paid', 'own')
CHOICE_ROWS = ('price', 'sees', 'hides', 'good', 'never', 'begin')
#: The buttons under the first pictures: a file of the release or the name of a link.
BUTTONS = {'android': 'workbench-vpn-{version}-android-arm64.apk', 'iphone': '@start_iphone', 'windows': 'proxy-workbench-{version}-windows-x64-setup.exe',
           'mac': '#download', 'linux': 'proxy-workbench-{version}-linux-x86_64.AppImage'}
BUTTON_ORDER = ('android', 'windows', 'mac', 'linux', 'iphone')
#: GitHub does not close ** between a sign and a letter of these languages, so their bold words are written as HTML.
NO_SPACES = ('ja', 'zh-CN', 'fa', 'ar', 'hi', 'ko', 'ur', 'bn', 'my')
SCRIPT = """```sh
# {one}
curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'

# {five}
proxy-workbench run --url https://example.com/ --check-as-collected --want 5 --cancel-on-goal
```"""
HASH_COMMANDS = """Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`"""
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
    return dict(sources=sum(item['enabled_by_default'] for item in lists), quick=sum('quick' in item['sets'] for item in lists),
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
        text = LINK.sub(lambda match: f']({link(match[1])}){mark if foreign(match[1]) else ""}', own.get(key, english[key]))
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
    bold = re.search(r'\*\*(.+?)\*\*', text)[1]
    link = re.match(r'\[([^\]]+)\]\(([^)]+)\)', bold)
    return [link[1], link[2]] if link else [bold.rstrip(' ,.:。、，'), '']


def front(common, texts, version=PRODUCT_VERSION):
    """Everything the website takes from the README, as one JSON file for all languages."""
    english = texts['en']
    keys = [key for key in english if key.partition('.')[0] not in README_ONLY]
    pages = {}
    for code, own in texts.items():
        _, t = reader(code, own, english, common, version, mark_prefix='docs/start/')
        pages[code] = {key: re.sub(r'\]\(([^)]+)\)', lambda match: f']({site_address(match[1], code)})', t(key, '<sup>EN</sup>'))
                       for key in keys}
    # The front page names every function in a word or two: the bold words of its line.
    names = {code: {key: function_name(page[key]) for part in FEATURES for key in lines(part, english)}
             for code, page in pages.items()}
    parts = [{'id': part, 'lines': lines(part, english), 'note': f'{part}.note' in english, 'expert': part in EXPERT} for part in FEATURES]
    data = {'parts': parts, 'limits': lines('limits', english), 'choices': CHOICES, 'rows': CHOICE_ROWS, 'names': names, 'texts': pages}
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
        return re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text) if code in NO_SPACES and key in own else text

    def items(part):
        note = [t(f'{part}.note')] if f'{part}.note' in english else []
        # On the page itself the link is enough, the website needs the bold words as names.
        return ['\n'.join('- ' + re.sub(r'(\*\*|<b>)(.+?)(\*\*|</b>)', r'\2', t(name), count=1) for name in lines(part, english)), *note]

    def shot(name):
        own_picture = f'{SHOTS}/{name}.{code}.webp'
        return own_picture if (ROOT / own_picture).is_file() else f'{SHOTS}/{name}.webp'

    def picture(name, words, width):
        """A page of the computer has a light and a dark picture, a page of the phone is always dark."""
        words = plain(words)
        if name == 'android-film':          # It moves only for those who like that. The others see its last picture.
            return (f'<picture><source media="(prefers-reduced-motion: reduce)" srcset="{shot("android-on")}">'
                    f'<img src="{shot(name)}" alt="{words}" width="{width}"></picture>')
        if name.startswith('android-'):
            return f'<img src="{shot(name)}" alt="{words}" width="{width}">'
        return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{shot(name + "-dark")}">'
                f'<img src="{shot(name + "-light")}" alt="{words}" width="{width}"></picture>')

    def linked(name, words, width, target):
        return f'<a href="{link(target)}">{picture(name, words, width)}</a>'

    def badge(name, address, target):
        return f'<a href="{target}"><img src="{BADGES}/{address}" alt="{t(f"badge.{name}")}" height="20"></a>'

    def button(name, place):
        target = link(place[1:]) if place[0] == '@' else place if place[0] == '#' else download + asset(place)
        return f'<a href="{target}"><img src="docs/assets/buttons/{name}.svg" height="44" alt="{t(f"button.{name}")}"></a>'

    def asset(name):
        name = name.format(version=version)
        if name not in assets:
            raise ValueError(f'release v{version} has no file {name}')
        return name

    def steps(name):
        return '\n'.join(f'{number}. {t(f"{name}.step{number}")}' for number in (1, 2, 3))

    def closed(title, *parts):
        """A long part of the page, closed until somebody wants it."""
        return '\n\n'.join([f'<details>\n<summary><b>{title}</b></summary>', *parts, '</details>'])

    def fold(part):
        """A long list, closed: its name and how many functions it has."""
        return closed(f'{t(f"{part}.title")}</b> · <b>{len(lines(part, english))}', *items(part))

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
        return '\n'.join(f'<a href="https://github.com/{person["login"]}"><img src="https://avatars.githubusercontent.com/u/'
                         f'{person["id"]}?s=96&amp;v=4" alt="{person["login"]}" title="{person["login"]}" width="48" height="48"></a>'
                         for person in community[PEOPLE]['people'])

    languages = ' · '.join(f'<b>{item["name"]}</b>' if item['code'] == code
                           else f'<a href="{readme_name(item["code"])}">{item["name"]}</a>'
                           for item in common['languages'])
    label = {name: quote(t(f'badge.{name}')) for name in ('version', 'downloads', 'license')}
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
    live_block = (
        '<div align="center">\n\n'
        f'{live_badges}<br>\n'
        f'<sub>{t("live.label")} <a href="{live_url}">{t("live.page")}</a> · '
        f'<a href="{LIVE_BRANCH}">{t("live.branch")}</a> · '
        f'<a href="{LIVE_RAW}fresh.txt">{t("live.servers")}</a> · '
        f'<a href="{LIVE_RAW}proxies.txt">{t("live.proxies")}</a></sub>\n\n'
        '</div>'
    )
    sample = f'<sub>{t("top.sample")}</sub>'
    blocks = [
        f'<!-- Generated. Edit packaging/readme/{code}.yml and run python packaging/readme/build.py -->',
        # The first screen: what it is, one reason for both halves, the two halves, the app itself and the files.
        f'<div align="center">\n\n<sub{latin}>{languages}</sub>', f'<img src="{common["icon"]}" alt="" width="88">', '# Proxy Workbench', '### ' + re.sub(r'([.。]) ?(?=\S)', r'\1<br>', t('intro.line'), count=1),
        *(t(f'intro.{name}') for name in ('what', 'vpn', 'proxies', 'check')), badges,
        ' '.join([linked('connected', 'open.alt', 410, 'start_connect'), linked('quick-start-found', 'proxies.alt', 410, 'start_find')]), sample,
        ' '.join(button(name, BUTTONS[name]) for name in BUTTON_ORDER), f'<sub>{t("top.files")}</sub>', t('top.jump') + f' · [YouTube]({link("youtube")}) · [TikTok]({link("tiktok")}) · [Instagram]({link("instagram")})', '</div>',
        f'> {t("intro.free")}',
        live_block,

        # Two roads of three steps. Whoever knows nothing about networks needs nothing below the files.
        '<a id="free-vpn"></a>', f'## {t("open.heading")}', steps('open'), f'[{t("open.link")}]({link("start_connect")})',
        '<p align="center">' + ' '.join(linked(name, f'phone.alt_{words}', '31%', 'start_android')
                                 for name, words in (('android-film', 'film'), ('android-countries', 'countries'), ('android-own-proxy', 'proxy'))) + f'<br><sub>{t("top.phone")}<br>{t("phone.film")}</sub></p>',

        '<a id="free-proxies"></a>', f'## {t("proxies.heading")}', steps('proxies'), t('proxies.fast'), t('proxies.phone'), f'[{t("proxies.link")}]({link("start_find")})',

        # Everything about safety in one place: a small table, the one surprise, the rest closed.
        '<a id="know"></a>', f'## {t("limits.title")}',
        table([t('choice.what'), t('choice.row.sees'), t('choice.row.good')],
              [[f'{bold(t(f"choice.{name}"))}<br><sub>{t(f"choice.{name}.price")}</sub>', t(f'choice.{name}.sees'),
                f'{t(f"choice.{name}.good")}<br>{bold(t("choice.row.never") + ":")} {t(f"choice.{name}.never")}'] for name in CHOICES]),
        t('limits.owner'), closed(t('more.limits'), '\n'.join(f'- {t(name)}' for name in lines('limits', english) if name != 'limits.owner'),
                                  f'{t("privacy.local")} {t("privacy.others")}'),
        t('privacy.terms'),
        closed(t('verify.title'), '\n'.join(f'- {t(name)}' for name in lines('verify', english)), t('download.component')),

        '<a id="download"></a>', f'## {t("download.title")}',
        # The way to check a file stands before the table of the files.
        f'<a id="check-the-file"></a>\n\n<details>\n<summary>{t("unsigned.title")}</summary>',
        ' '.join(t(f'unsigned.{name}') for name in ('warning', 'compare', 'stop', 'meaning')),
        t('unsigned.file'), ltr(HASH_COMMANDS), f'{t("unsigned.link")}. {t("unsigned.mac")} {t("unsigned.update")}',
        '</details>',
        ltr(table([t('table.system'), t('table.download')],
                  [[t(row['system']), ' · '.join(map(cell, row['files']))] for row in common['downloads']])),
        ' · '.join([f'[{t("asset.all")}]({REPOSITORY}/releases/tag/v{version})', f'[SHA256SUMS]({link("sums")})',
                    f'[{t("asset.source")}]({download}proxy-workbench-v{version}.tar.gz)']),
        # Asked once, after everything a beginner needs.
        t('star.give'), f'<a href="{REPOSITORY}"><img src="{STAR}" height="44" alt="Star"></a>', t('download.pass'),

        # Below this line stands everything, first for everybody, then for experienced people.
        '---', '<a id="everything"></a>', f'# {t("features.title")}',
        f'## {t("easy.title")}', works(), t('easy.text'), *map(fold, EASY),

        '<a id="experts"></a>', f'## {t("expert.title")}', t('expert.text'), *map(fold, EXPERT),
        closed(t('better.title'), f'<p align="center">{linked("proxies", "proxies.alt_list", "100%", "start_find")}<br><sub>{t("top.short")}</sub></p>', t('better.text'),
               table(['', t('better.list'), t('better.app')], [[bold(t(f'better.{row}')), t(f'better.{row}.list'), t(f'better.{row}.app')] for row in ('when', 'where', 'what', 'dead')]),
               t('better.last'), bold(t('measure.title')), '\n'.join(f'- {t(f"measure.{name}")}' for name in ('always', 'button', 'country', 'advanced'))),
        closed(t('script.title'), ltr(SCRIPT.format(one=t('script.one'), five=t('script.five'))), t('script.more')),
        t('more.all'),

        '<a id="guides"></a>', f'## {t("guides.title")}', t('guides.text'),
        '\n'.join(f'- {t(f"guides.{name}")}' for name in ('open', 'proxies', 'people', 'trouble', 'expert')), t('guides.line'),

        '<a id="where-it-works"></a>', f'## {t("works.title")}', *where(),

        '<a id="help"></a>', f'## {t("help.title")}', '\n'.join(f'- {t(name)}' for name in lines('help', english)),
        t('contributing.text'), t('contributing.thanks'), faces(),

        f'## {t("developers.title")}', t('developers.how'), ltr(DRAWING), t('developers.text'), MCP_BADGE,
        f'## {t("folders.title")}', '\n'.join(f'- [`{name[8:]}`]({name[8:]}): {t(name)}' for name in lines('folders', english)),
        '<a id="license"></a>', f'## {t("license.title")}', t('license.text') + ' · ' + t('license.more'),
    ]
    if any('<sup>EN</sup>' in block for block in blocks):
        blocks.insert(blocks.index('<a id="guides"></a>') + 3, t('guides.english'))
    if is_rtl:
        blocks = [blocks[0], '<div dir="rtl">', *blocks[1:], '</div>']
    if code == 'en':
        blocks.append(MCP_NAME)
    return near('\n\n'.join(blocks) + '\n', code)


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
