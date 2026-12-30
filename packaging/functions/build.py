"""The pages with every function of the program, made from the lists in this folder.

    python packaging/functions/build.py                    write docs/program/functions*.md and the list for the map
    python packaging/functions/build.py --check            fail when a page differs from the lists
    python packaging/functions/build.py --take FOLDER      take new lists from FOLDER, then write the pages
    python packaging/functions/build.py --missing FILE     also write the functions without a good guide to FILE

vpn, proxies, gateway, phone and system are the five areas. A function has an id, a group, a level (simple or expert),
its name and one sentence in both languages, the place in the program and its guide. Add where_en alongside where
to publish the location in both languages. groups.json has the English names,
guides.json the guides that were written after the lists: they count more than what a list says, edits.json doubles and
better words. An unfinished function counts when the tree of its author is no longer in `waiting` there.
A page is written only when all five areas are there: half a list would look like all of it.

The functions for experienced people have a page of their own, functions-expert.md: one page with all of them was heavy on
a slow network. functions.md keeps their headings, and _layouts/doc.html brings the lists in when a reader comes near them.
"""
import argparse
from functools import cache
from itertools import product
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
AREAS = ('vpn', 'proxies', 'gateway', 'phone', 'system')
FIELDS = ('id', 'group', 'level', 'ru', 'en', 'what_ru', 'what_en', 'where', 'guide', 'guide_ok')
PAGE = 'docs/program/functions'
EXPERT = PAGE + '-expert'
MAP = 'docs/development/functions-data.js'
TEXT = {
    'en': dict(title='All functions', other='[Русский](functions.ru.md)', count='Version {version} includes {count:,} functions. Everyday tasks come first, followed by advanced tools.',
               simple='For everybody', expert='For experienced people', other_expert='[Русский](functions-expert.ru.md)',
               expert_title='Functions for experienced people', expert_page='{count} functions for experienced people', part='{count} functions in this part',
               back='These are the advanced tools of version {version}: {count} functions. The everyday ones are on the page [All functions](functions.md).',
               areas=('VPN and connected devices', 'Proxies', 'The gateway and the API', 'The Android app', 'The program itself')),
    'ru': dict(title='Все функции', other='[English](functions.md)', count='В списке для версии {version} всего {count} {noun}. Сначала идут повседневные задачи, затем инструменты для опытных пользователей.',
               simple='Для всех', expert='Для опытных', other_expert='[English](functions-expert.md)',
               expert_title='Функции для опытных', expert_page='Функции для опытных ({count})', part='В этой части {count} {noun}',
               back='Инструменты версии {version} для опытных пользователей: {count} {noun}. Повседневные задачи собраны на странице [Все функции](functions.ru.md).',
               areas=('VPN и другие устройства', 'Прокси', 'Шлюз и API', 'Приложение для Android', 'Сама программа')),
}


def note(name):
    path = HERE / name
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


def here(area, row, waiting):
    """Whether the program has the function. `proof` names its code, for an unfinished one in the tree of its author."""
    tree = re.match(r'\.\./([\w-]+)/', row.get('proof') or '')
    return row.get('state', 'works') == 'works' or area not in waiting and not (tree and tree[1] in waiting)


def load(folder):
    """{area: functions of this program}. A list from outside has more fields than a list of this folder."""
    found, guides, edits = {}, note('guides.json'), note('edits.json')
    for area in AREAS:
        path = folder / f'{area}.json'
        if path.is_file():
            found[area] = [{key: row[key] for key in FIELDS} | edits['change'].get(row['id'], {})
                           | ({'where_en': row['where_en']} if 'where_en' in row else {})
                           | {'group': edits['groups'].get(area, {}).get(row['group'], row['group'])}
                           | ({'guide': guides[row['id']], 'guide_ok': True} if row['id'] in guides else {})
                           for row in json.loads(path.read_text(encoding='utf-8')) if row['id'] not in edits['drop'] and here(area, row, edits['waiting'])]
    return found


@cache
def guide(path, code):
    """The document in this language, else in the other one. The lists name it without its folder or with an earlier one."""
    if not path:
        return None
    stem = re.sub(r'(\.(ru|en))?\.md(#.*)?$', '', path.rpartition('/')[2])
    endings = ('.ru.md', '.md', '.en.md') if code == 'ru' else ('.md', '.en.md', '.ru.md')
    for ending in endings:
        places = [item for item in (ROOT / 'docs').rglob(stem + ending) if item.parent.name not in ('readme', 'contributing')]
        if len(places) == 1:
            return places[0]
    return None


def problems(areas, groups):
    rows = [row for area in areas.values() for row in area]
    ids, found = [row['id'] for row in rows], []
    found += [f'{name}: twice' for name in sorted({name for name in ids if ids.count(name) > 1})]
    for row in rows:
        found += [f'{row["id"]}: no {key}' for key in ('ru', 'en', 'what_ru', 'what_en', 'group') if not str(row[key] or '').strip()]
        if row['level'] not in ('simple', 'expert'):
            found.append(f'{row["id"]}: level {row["level"]}')
        if row['group'] not in groups:
            found.append(f'groups.json has no English name for {row["group"]}')
        if row['guide_ok'] and guide(row['guide'], 'ru') is None:
            found.append(f'{row["id"]}: no document {row["guide"]}')
    return list(dict.fromkeys(found))


def function_word(count):
    if 11 <= count % 100 <= 14:
        return 'функций'
    if count % 10 == 1:
        return 'функция'
    return 'функции' if 2 <= count % 10 <= 4 else 'функций'


def render(code, areas, groups, version, page='all'):
    """`all` has the everyday functions and the headings of the others, `expert` has the lists under those headings."""
    text, rows = TEXT[code], [row for area in AREAS for row in areas[area]]
    level = 'simple' if page == 'all' else 'expert'
    many = lambda rows: dict(count=len(rows), noun=function_word(len(rows)), version=version)
    chosen = {name: {area: [row for row in areas[area] if row['level'] == name] for area in AREAS} for name in ('simple', 'expert')}
    links = lambda name: ' · '.join(f'[{title}](#{name}-{area})' for area, title in zip(AREAS, text['areas']) if chosen[name][area])
    opening = lambda title: [f'---\ntitle: "{title}"\n---\n\n<!-- Generated. Edit packaging/functions/*.json and run python packaging/functions/build.py -->']
    if page == 'all':
        blocks = opening(f'All {len(rows):,} functions' if code == 'en' else f'Все функции ({len(rows)})')
        blocks += [f'# {text["title"]}', text['other'], text['count'].format(**many(rows)),
                   '\n'.join(f'- {text[name]}: {links(name)}' for name in ('simple', 'expert')), f'## {text["simple"]}']
    else:
        experts = [row for row in rows if row['level'] == 'expert']
        blocks = opening(text['expert_page'].format(**many(experts)))
        blocks += [f'# {text["expert_title"]}', text['other_expert'], text['back'].format(**many(experts)), f'- {links("expert")}']
    for area, title in zip(AREAS, text['areas']):
        mine = chosen[level][area]
        if mine:
            blocks += [f'<a id="{level}-{area}"></a>', f'{"###" if page == "all" else "##"} {title}']
        for group in dict.fromkeys(row['group'] for row in mine):
            lines = []
            for row in mine:
                if row['group'] == group:
                    page_of = guide(row['guide'], code) if row['guide_ok'] else None
                    name = f'[{row[code]}]({"../" + page_of.relative_to(ROOT / "docs").as_posix()})' if page_of else row[code]
                    if page_of and code == 'en' and page_of.name.endswith('.ru.md'):
                        name += ' (in Russian)'
                    place = ''
                    if row.get('where_en'):
                        location = row['where_en'] if code == 'en' else row['where']
                        place = f' · `{location}`'
                    lines.append(f'- {name}. {row["what_" + code]}{place}')
            blocks += [f'**{group if code == "ru" else groups[group]}**', '\n'.join(lines)]
    if page == 'all':
        blocks.append(f'## {text["expert"]}')
        there = Path(EXPERT).name + ('.md' if code == 'en' else f'.{code}.md')
        for area, title in zip(AREAS, text['areas']):
            if chosen['expert'][area]:
                blocks += [f'<a id="expert-{area}"></a>', f'### {title}', f'[{text["part"].format(**many(chosen["expert"][area]))}]({there}#expert-{area})']
    return '\n\n'.join(blocks).replace('](../program/', '](') + '\n'


def pages(names):
    """{guide: its address on the site}. A document that the site leaves out begins with `!` and is read on GitHub."""
    from proxy_workbench.workspace.yaml import loads_yaml
    docs = ROOT / 'docs'
    left_out = loads_yaml((docs / '_config.yml').read_text(encoding='utf-8'))['exclude']
    found = {}
    for path in sorted(docs.rglob('*.md')):
        place = path.relative_to(docs).as_posix()
        if path.name in names and place.partition('/')[0] not in ('readme', 'contributing'):
            hidden = any(place == item or place.startswith(item.rstrip('/') + '/') for item in left_out)
            found[path.name] = '!' + place if hidden else (place if place.startswith('start/') else path.name).removesuffix('.md') + '.html'
    return found


def map_data(areas):
    """The same functions for the map of functions and plans, in Russian like the page: one short row for each."""
    rows, names = [], set(re.findall(r'"guide": "([^"]+)"', (ROOT / 'docs/development/roadmap-data.js').read_text(encoding='utf-8')))
    for number, area in enumerate(AREAS):
        for row in areas[area]:
            page = guide(row['guide'], 'ru') if row['guide_ok'] else None
            place = ' · ' + row['where'] if row.get('where_en') else ''
            rows.append([row['id'], number, row['group'], row['ru'], row['what_ru'] + place, page.name if page else ''])
            names.add(rows[-1][-1])
    lines = ',\n'.join('  ' + json.dumps(row, ensure_ascii=False) for row in rows)
    return ('// Generated by packaging/functions/build.py from the lists beside it.\n'
            f'const functionItems = [\n{lines}\n];\n'
            f'const guidePages = {json.dumps(pages(names), ensure_ascii=False, indent=1)};\n')


def catalog_version(product_version):
    """The release tables can be ready before the application version changes."""
    roadmap = (ROOT / 'docs/development/roadmap-data.js').read_text(encoding='utf-8')
    items = json.loads(roadmap.removeprefix('const roadmapItems = ').removesuffix(';\n'))
    releases = [item['next'] for item in items if item.get('next') and item['status'] in ('review', 'verified')]
    latest = max((tuple(map(int, version.split('.'))) for version in releases), default=())
    if latest > tuple(map(int, product_version.split('.')[:2])):
        return f'{latest[0]}.{latest[1]}.0'
    return product_version


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--take', type=Path, metavar='FOLDER')
    parser.add_argument('--missing', type=Path, metavar='FILE')
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    from proxy_workbench.base.branding import PRODUCT_VERSION

    if args.take:
        for area, rows in load(args.take).items():
            (HERE / f'{area}.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    areas, groups = load(HERE), json.loads((HERE / 'groups.json').read_text(encoding='utf-8'))
    found = problems(areas, groups)
    if found:
        print(*found, sep='\n', file=sys.stderr)
        return 1
    if args.missing:
        rows = [row | {'area': area} for area, items in areas.items() for row in items if not row['guide_ok']]
        args.missing.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print(f'Without a good guide: {len(rows)}')
    absent = [area for area in AREAS if area not in areas]
    if absent:
        print('No page yet, these areas are missing:', ', '.join(absent))
        return 0
    stale = []
    version = catalog_version(PRODUCT_VERSION)
    for code, (page, place) in product(TEXT, (('all', PAGE), ('expert', EXPERT))):
        path, text = ROOT / (place + ('.md' if code == 'en' else f'.{code}.md')), render(code, areas, groups, version, page)
        if not path.is_file() or path.read_text(encoding='utf-8') != text:
            stale.append(path.name)
            if not args.check:
                path.write_text(text, encoding='utf-8', newline='\n')
    path, text = ROOT / MAP, map_data(areas)
    if not path.is_file() or path.read_text(encoding='utf-8') != text:
        stale.append(path.name)
        if not args.check:
            path.write_text(text, encoding='utf-8', newline='\n')
    print(('Run python packaging/functions/build.py: ' if args.check else 'Written: ') + ', '.join(stale) if stale else 'All pages are current')
    return 1 if args.check and stale else 0


if __name__ == '__main__':
    raise SystemExit(main())
