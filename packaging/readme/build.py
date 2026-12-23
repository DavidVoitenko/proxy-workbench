"""Render every README*.md of the repository from the strings in this folder.

    python packaging/readme/build.py                    write the files
    python packaging/readme/build.py --check            fail when a file differs from its source
    python packaging/readme/build.py --check --strict   also fail when a translation is incomplete
    python packaging/readme/build.py --missing          list the strings each language still needs

The same strings are the front page and the page of all functions of the website: they are
written to docs/_data/front.json with links that work there.

Each fact has one place: the version is in proxy_workbench/branding.py, links,
languages and downloads are in common.yml, text is in <language>.yml with en.yml
as the reference. A string that a language does not have yet appears in English.
"""
import argparse
from html import escape
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging' / 'community')]
from proxy_workbench.branding import PRODUCT_VERSION
from proxy_workbench.release_provenance import asset_names
from proxy_workbench.workspace_yaml import loads_yaml
from report_form import countries


HERE = Path(__file__).resolve().parent
REPOSITORY = 'https://github.com/DavidVoitenko/proxy-workbench'
WEBSITE = 'https://davidvoitenko.github.io/proxy-workbench/'
BADGES = 'https://img.shields.io'
SITE = 'docs/_data/front.json'
#: The two drawn buttons: one word for a language, and the word that GitHub itself writes on its button.
BUTTONS = 'docs/assets/readme'
STAR = f'{BUTTONS}/star.svg'
#: What people reported, written by packaging/community/where_it_works.py, and who has helped, by thanks.py.
WORKS, PEOPLE = 'works.json', 'people.json'
WAYS = ('direct', 'server', 'tor')
#: More rows than these make the page long. The rest is behind the link to all reports.
MAX_COUNTRIES = 12
#: Strings of the README that the website has no place for or says in its own words.
README_ONLY = ('badge', 'can', 'table', 'system', 'asset', 'unsigned', 'download', 'developers', 'contributing', 'license',
               'works', 'help')
FIELD = re.compile(r'\{([^{}]*)\}')
LINK = re.compile(r'\]\(@([a-z0-9_]+)\)')
# The parts of "Everything it can do" in their order. The lines of a part and their order come from en.yml.
FEATURES = ('vpn', 'android', 'iphone', 'ai', 'allowed', 'people', 'find', 'address', 'export', 'auto', 'comfort', 'expert')
CHOICES = ('free', 'paid', 'own')
CHOICE_ROWS = ('price', 'speed', 'sees', 'good', 'begin')
HASH_COMMANDS = """Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`"""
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

    data = loads_yaml((folder / name).read_bytes(), object_pairs_hook=unique)
    if pairs:
        raise ValueError(f'{name}: repeated {", ".join(pairs)}')
    return data


def readme_name(code):
    return 'README.md' if code == 'en' else f'README.{code}.md'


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


def button(word, icon, color):
    """A rounded button as an SVG file: no foreign server, no script, the same on every theme."""
    width = 96 + round(sum(24 if ord(char) > 0x2e80 else 13.5 for char in word))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="56" viewBox="0 0 {width} 56" role="img" '
            f'aria-label="{escape(word)}"><rect x="1" y="1" width="{width - 2}" height="54" rx="27" fill="{color}" '
            f'stroke="#fff" stroke-opacity=".28" stroke-width="2"/>'
            f'<path d="{icon}" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
            f'<text x="{(width + 32) // 2}" y="36" text-anchor="middle" fill="#fff" font-size="23" font-weight="700" '
            f'font-family="-apple-system,BlinkMacSystemFont,Segoe UI,Noto Sans,Helvetica,Arial,sans-serif">{escape(word)}</text></svg>\n')


def buttons(texts):
    """The files of both buttons. The word Download is the head of the table below it."""
    down = 'M34 16v18m-8-8 8 8 8-8M24 41h20'
    star = 'm34 15 4 8.4 9.2 1.2-6.7 6.4 1.6 9.1-8.1-4.4-8.1 4.4 1.6-9.1-6.7-6.4 9.2-1.2z'
    files = {f'{BUTTONS}/download.{code}.svg': button(own.get('table.download', texts['en']['table.download']), down, '#0b7d53')
             for code, own in texts.items()}
    return files | {STAR: button('Star', star, '#24292f')}


def default_sources():
    catalog = json.loads((ROOT / 'proxy_workbench' / 'source-catalog.json').read_text(encoding='utf-8'))
    return sum(source['enabled_by_default'] for source in catalog['sources'])


def translated(path, code):
    """The page of this language when it exists, else the default one."""
    name, mark, anchor = path.partition('#')
    own = f'{name[:-3]}.{code}.md'
    return own + mark + anchor if name.endswith('.md') and '://' not in name and (ROOT / own).is_file() else path


def reader(code, own, english, common, version=PRODUCT_VERSION):
    """Two functions for one language: the address of a link and a finished string."""
    values = dict(version=version, sources=default_sources())

    def link(name):
        choice = common['links'][name]
        return (choice.get(code) or translated(choice['default'], code)).replace('{version}', version)

    def t(key):
        text = LINK.sub(lambda match: f']({link(match[1])})', own.get(key, english[key]))
        return FIELD.sub(lambda match: str(values[match[1]]), text)

    return link, t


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
        return name[5:-3] + '.html' + mark + anchor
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
        _, t = reader(code, own, english, common, version)
        pages[code] = {key: re.sub(r'\]\(([^)]+)\)', lambda match: f']({site_address(match[1], code)})', t(key))
                       for key in keys}
    # The front page names every function in a word or two: the bold words of its line.
    names = {code: {key: function_name(page[key]) for part in FEATURES for key in lines(part, english)}
             for code, page in pages.items()}
    parts = [{'id': part, 'lines': lines(part, english), 'note': f'{part}.note' in english} for part in FEATURES]
    data = {'parts': parts, 'limits': lines('limits', english), 'choices': CHOICES, 'rows': CHOICE_ROWS, 'names': names, 'texts': pages}
    return json.dumps(data, ensure_ascii=False, indent=1) + '\n'


def render(code, own, english, common, version=PRODUCT_VERSION, assets=None, facts=None):
    assets = asset_names('v' + version) if assets is None else assets
    download = f'{REPOSITORY}/releases/download/v{version}/'
    link, t = reader(code, own, english, common, version)

    def items(part):
        note = [t(f'{part}.note')] if f'{part}.note' in english else []
        return ['\n'.join(f'- {t(name)}' for name in lines(part, english)), *note]

    def picture(name, words, width):
        shot = common['pictures'][name]
        return f'<img src="{shot.get(code, shot["default"])}" alt="{t(words)}" width="{width}">'

    def badge(name, address, target):
        return f'<a href="{target}"><img src="{BADGES}/{address}" alt="{t(f"badge.{name}")}" height="20"></a>'

    def entrance(name, target):
        steps = [f'**{number}.** {t(f"{name}.step{number}")}' for number in (1, 2, 3)]
        return ['<td width="50%" valign="top">', f'### {t(f"{name}.title")}', t(f'{name}.who'), *steps,
                f'**[{t(f"{name}.link")} →]({target})**', '</td>']

    def cell(file):
        label = t(file['text']) if 'text' in file else file['label']
        if 'link' in file:
            return f'[{label}]({link(file["link"])})'
        name = file['name'].format(version=version)
        if name not in assets:
            raise ValueError(f'common.yml: release v{version} has no file {name}')
        return f'[{label}]({download}{name})'

    def table(head, rows):
        return '\n'.join('| ' + ' | '.join(row) + ' |' for row in (head, ['---'] * len(head), *rows))

    def where():
        """What people wrote about their networks, or the plain truth that nobody has written yet."""
        rows = facts['works']['rows'][:MAX_COUNTRIES]
        ask = f'{t("works.link")} {t("help.public")}'
        if not rows:
            return [t('works.none'), ask]
        names = countries() if code == 'ru' else {}
        shares = [[' / '.join(map(str, row[place])) if row.get(place) else '' for place in ('mobile', 'home')] for row in rows]
        return [t('works.text'),
                table([t(f'works.{name}') for name in ('country', 'mobile', 'home', 'way')],
                      [[names.get(row['country'], row['country']), *share, t(f'works.way.{row["way"]}') if row.get('way') else '']
                       for row, share in zip(rows, shares)]),
                f'{ask} [{t("works.all")}]({link("reports")}) · {facts["works"]["updated"]}']

    def faces():
        """Everybody who has helped, with the picture of the profile. Served by GitHub, not by a third party."""
        return '\n'.join(f'<a href="https://github.com/{person["login"]}"><img src="https://avatars.githubusercontent.com/u/'
                         f'{person["id"]}?s=96&amp;v=4" alt="{person["login"]}" title="{person["login"]}" width="48" height="48"></a>'
                         for person in facts['people'])

    facts = dict(works=json.loads((HERE / WORKS).read_text(encoding='utf-8')),
                 people=json.loads((HERE / PEOPLE).read_text(encoding='utf-8'))['people']) if facts is None else facts
    languages = ' · '.join(f'<b>{item["name"]}</b>' if item['code'] == code
                           else f'<a href="{readme_name(item["code"])}">{item["name"]}</a>'
                           for item in common['languages'])
    hero = common['hero']
    label = {name: quote(t(f'badge.{name}')) for name in ('version', 'downloads', 'license')}
    # No link to a release before the way to check a file.
    project = REPOSITORY.removeprefix('https://github.com/')
    badges = ' '.join([
        badge('version', f'github/v/release/{project}?label={label["version"]}&color=0f9d6b', '#download'),
        badge('downloads', f'github/downloads/{project}/total?label={label["downloads"]}&color=0f9d6b', '#download'),
        badge('license', f'static/v1?label={label["license"]}&message=MIT&color=0f9d6b', link('license'))]).replace('&', '&amp;')
    #: What stands after the lines of a part.
    shown = {'android': ['<p>' + ' '.join(picture(f'phone_{name}', f'phone.alt_{name}', '30%') for name in ('on', 'countries', 'proxy')) + '</p>'],
             'find': [f'<a href="{link("start_find")}">{picture("proxies", "proxies.alt", "100%")}</a>']}
    blocks = [
        f'<!-- Generated. Edit packaging/readme/{code}.yml and run python packaging/readme/build.py -->',
        f'<div align="center">\n\n<picture><source media="(prefers-color-scheme: dark)" srcset="{hero["dark"]}">'
        f'<img src="{hero["light"]}" alt="{t("intro.alt")}" width="100%"></picture>',
        '# Proxy Workbench', f'**{t("intro.line")}**', t('intro.press'),
        # The first thing to press. It leads to the files of the release, which begin right below.
        f'<a href="#download"><img src="{BUTTONS}/download.{code}.svg" alt="{t("table.download")}" height="56"></a>',
        t('intro.systems'), badges, f'<sub>{languages}</sub>', '</div>',
        '<a id="download"></a>', f'## {t("download.title")}', f'{t("download.first")} {t("download.component")}',
        # The way to check a file stands before the first file.
        f'<details>\n<summary>{t("unsigned.title")}</summary>',
        ' '.join(t(f'unsigned.{name}') for name in ('warning', 'compare', 'stop', 'meaning')),
        t('unsigned.file'), HASH_COMMANDS, f'{t("unsigned.link")}. {t("unsigned.mac")} {t("unsigned.update")}',
        '</details>',
        table([t('table.system'), t('table.download')],
              [[t(row['system']), ' · '.join(map(cell, row['files']))] for row in common['downloads']]),
        ' · '.join([f'[{t("asset.all")}]({REPOSITORY}/releases/tag/v{version})', f'[SHA256SUMS]({link("sums")})',
                    f'[{t("asset.source")}]({download}proxy-workbench-v{version}.tar.gz)']),
        t('download.pass'),
        # The application as it is, on a computer and beside it on a phone.
        f'<p align="center"><a href="{link("start_connect")}">{picture("open", "open.alt", "76%")}</a> '
        f'<a href="{link("start_android")}">{picture("phone_on", "phone.alt_on", "21%")}</a></p>',
        '<table>\n<tr>', *entrance('open', link('start_connect')), *entrance('proxies', link('start_find')),
        '</tr>\n</table>',
        f'## {t("choice.title")}', t('choice.text'),
        table(['', *(t(f'choice.{name}') for name in CHOICES)],
              [[f'**{t(f"choice.row.{row}")}**', *(t(f'choice.{name}.{row}') for name in CHOICES)]
               for row in CHOICE_ROWS]),
        f'## {t("features.title")}',
        table([t('can.what'), t('can.computer'), t('can.phone')],
              [[t(f'can.{name}'), *('✓' if place in places.split() else '' for place in ('computer', 'phone'))]
               for name, places in common['can'].items() if places != 'later']),
        # Asked once, after everything it can do and never before.
        f'{t("contributing.star")}\n\n<a href="{REPOSITORY}"><img src="{STAR}" alt="Star" height="44"></a>\n\n{t("contributing.noaccount")}',
        *(block for part in FEATURES for block in (f'### {t(f"{part}.title")}', *items(part), *shown.get(part, []))),
        '<a id="where-it-works"></a>', f'## {t("works.title")}', *where(),
        f'## {t("guides.title")}', t('guides.text'),
        '\n'.join(f'- {t(f"guides.{name}")}' for name in ('open', 'proxies', 'people', 'trouble', 'expert')),
        t('guides.line'),
        f'## {t("limits.title")}', *items('limits'),
        f'## {t("privacy.title")}', f'{t("privacy.local")}<br>\n{t("privacy.others")}',
        f'## {t("developers.title")}', t('developers.text'), MCP_BADGE,
        '<a id="help"></a>', f'## {t("help.title")}', t('help.public'), '\n'.join(f'- {t(name)}' for name in lines('help', english)),
        t('contributing.text'), t('contributing.thanks'), faces(),
        f'## {t("license.title")}', t('license.text'),
    ]
    if code == 'en':
        blocks.append(MCP_NAME)
    return '\n\n'.join(blocks) + '\n'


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


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true', help='compare the files and write nothing')
    parser.add_argument('--strict', action='store_true', help='fail when a translation is incomplete')
    parser.add_argument('--missing', action='store_true', help='list the missing strings and stop')
    args = parser.parse_args(argv)
    try:
        common, texts = catalog()
        pages = {readme_name(code): render(code, own, texts['en'], common) for code, own in texts.items()}
        pages[SITE] = front(common, texts)
        pages |= buttons(texts)
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    gaps = {code: keys for code, keys in missing(texts).items() if keys}
    if args.missing:
        for code, keys in gaps.items():
            print(f'{code}.yml, {len(keys)} of {len(texts["en"])}', *keys, sep='\n  ')
        return 1 if gaps and args.strict else 0
    stale = [name for name, text in pages.items()
             if not (ROOT / name).is_file() or (ROOT / name).read_text(encoding='utf-8') != text]
    if not args.check:
        (ROOT / BUTTONS).mkdir(parents=True, exist_ok=True)
        for name in stale:
            (ROOT / name).write_text(pages[name], encoding='utf-8', newline='\n')
        print(f'Written: {", ".join(stale) or "nothing, all files are current"}')
    elif stale:
        print(f'Run python packaging/readme/build.py: {", ".join(stale)}', file=sys.stderr)
    if gaps:
        print('Incomplete:', ', '.join(f'{code} {len(keys)}' for code, keys in gaps.items()))
    return 1 if (args.check and stale) or (args.strict and gaps) else 0


if __name__ == '__main__':
    raise SystemExit(main())
