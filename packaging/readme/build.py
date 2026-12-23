"""Render every README*.md of the repository from the strings in this folder.

    python packaging/readme/build.py                    write the files
    python packaging/readme/build.py --check            fail when a file differs from its source
    python packaging/readme/build.py --check --strict   also fail when a translation is incomplete
    python packaging/readme/build.py --missing          list the strings each language still needs

Each fact has one place: the version is in proxy_workbench/branding.py, links,
languages and downloads are in common.yml, text is in <language>.yml with en.yml
as the reference. A string that a language does not have yet appears in English.
"""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from proxy_workbench.branding import PRODUCT_VERSION
from proxy_workbench.release_provenance import asset_names
from proxy_workbench.workspace_yaml import loads_yaml


HERE = Path(__file__).resolve().parent
REPOSITORY = 'https://github.com/DavidVoitenko/proxy-workbench'
FIELD = re.compile(r'\{([^{}]*)\}')
LINK = re.compile(r'\]\(@([a-z0-9_]+)\)')
OPEN_FEATURES = ('keys', 'routes', 'nokey', 'why', 'server', 'phone', 'trouble')
PROXY_FEATURES = ('collect', 'check', 'use', 'connect')
LIMITS = ('networks', 'servers', 'anonymity', 'checks', 'laws', 'tested')
DEVELOPERS = ('api', 'mcp', 'n8n', 'docker', 'cli')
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


def numbers(version):
    return tuple(map(int, version.split('.')))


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


def default_sources():
    catalog = json.loads((ROOT / 'proxy_workbench' / 'source-catalog.json').read_text(encoding='utf-8'))
    return sum(source['enabled_by_default'] for source in catalog['sources'])


def render(code, own, english, common, version=PRODUCT_VERSION, assets=None):
    assets = asset_names('v' + version) if assets is None else assets
    download = f'{REPOSITORY}/releases/download/v{version}/'
    soon = numbers(version) < numbers(common['open_internet_since'])
    values = dict(version=version, sources=default_sources())

    def local(choice):
        return choice.get(code, choice['default'])

    def link(name):
        return local(common['links'][name]).replace('{version}', version)

    def t(key):
        text = LINK.sub(lambda match: f']({link(match[1])})', own.get(key, english[key]))
        return FIELD.sub(lambda match: str(values[match[1]]), text)

    def items(prefix, names):
        return '\n'.join(f'- {t(f"{prefix}.{name}")}' for name in names)

    def entrance(name, target, button, note=None):
        steps = [f'**{number}.** {t(f"{name}.step{number}")}' for number in (1, 2, 3)]
        return ['<td width="50%" valign="top">', f'### {t(f"{name}.title")}', t(f'{name}.who'),
                *([note] if note else []), *steps, f'**[{t(button)} →]({target})**', '</td>']

    def both(first, second):
        # What the reader can already download comes first.
        return [*second, *first] if soon else [*first, *second]

    def cell(file):
        label = t(file['text']) if 'text' in file else file['label']
        if 'link' in file:
            return f'[{label}]({link(file["link"])})'
        name = file['name'].format(version=version)
        if name not in assets:
            raise ValueError(f'common.yml: release v{version} has no file {name}')
        return f'[{label}]({download}{name})'

    def system(row):
        return t(row['system']) + (f'. {t(row["soon"])}' if soon and 'soon' in row else '')

    def out(item):
        return numbers(version) >= numbers(item.get('since', '0'))

    rows = [f'| {system(row)} | {" · ".join(map(cell, filter(out, row["files"])))} |' for row in common['downloads'] if out(row)]
    mark = f' ({t("open.soon.mark")})' if soon else ''
    languages = ' · '.join(f'**{item["name"]}**' if item['code'] == code
                           else f'[{item["name"]}]({readme_name(item["code"])})' for item in common['languages'])
    demo, shot = link('demo'), local(common['screenshot'])
    blocks = [
        f'<!-- Generated. Edit packaging/readme/{code}.yml and run python packaging/readme/build.py -->',
        f'<img src="{common["icon"]}" alt="" width="96" height="96">', '# Proxy Workbench', f'{t("intro.next" if soon else "intro.one")} {t("intro.two")}', languages,
        '<table>\n<tr>',
        *both(entrance('open', link('start_key'), 'open.button.soon', t('open.soon')) if soon
              else entrance('open', '#download', 'open.button'),
              entrance('proxies', demo, 'proxies.button')),
        '</tr>\n</table>',
        f'**[{t("download.title")}](#download)** · {t("guides.line")}',
        f'## {t("features.title")}',
        *both([f'### {t("open.title")}{mark}', items('features.open', OPEN_FEATURES)],
              [f'### {t("proxies.title")}', items('features.proxies', PROXY_FEATURES)]),
        f'<a href="{demo}"><img src="{shot}" alt="{t("screenshot.alt")}" width="900"></a>',
        f'*{t("screenshot.part")} {t("screenshot.caption")}*',
        '<a id="download"></a>', f'## {t("download.title")}',
        ' '.join([t('download.note'), *([] if soon else [t('download.component')]), t('download.update')]),
        '> ' + ' '.join([f'**{t("unsigned.title")}**', *(t(f'unsigned.{name}') for name in
                                                         ('warning', 'compare', 'stop', 'meaning', 'link'))]),
        f'<details>\n<summary>{t("unsigned.how")}</summary>', t('unsigned.file'), HASH_COMMANDS, '</details>',
        t('table.first'),
        '\n'.join([f'| {t("table.system")} | {t("table.download")} |', '| --- | --- |', *rows]),
        ' · '.join([f'[{t("asset.all")}]({REPOSITORY}/releases/tag/v{version})', f'[SHA256SUMS]({link("sums")})',
                    f'[{t("asset.source")}]({download}proxy-workbench-v{version}.tar.gz)']),
        f'## {t("limits.title")}', items('limits', LIMITS),
        f'## {t("privacy.title")}', f'{t("privacy.local")}<br>\n{t("privacy.others")}',
        f'## {t("developers.title")}', items('developers', DEVELOPERS), MCP_BADGE,
        f'## {t("contributing.title")}', t('contributing.text'), t('contributing.thanks'),
        f'[![{t("contributing.alt")}](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)]'
        f'({REPOSITORY}/graphs/contributors)',
        f'## {t("license.title")}', t('license.text'), t('license.links'),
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
