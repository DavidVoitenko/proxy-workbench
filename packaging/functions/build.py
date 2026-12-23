"""One page with every function of the program, made from the lists in this folder.

    python packaging/functions/build.py                    write docs/program/functions.md and functions.ru.md
    python packaging/functions/build.py --check            fail when a page differs from the lists
    python packaging/functions/build.py --take FOLDER      take new lists from FOLDER, then write the pages
    python packaging/functions/build.py --missing FILE     also write the functions without a good guide to FILE

vpn, proxies, gateway, phone and system are the five areas. A function has an id, a group, a level (simple or expert),
its name and one sentence in both languages, the place in the program and its guide. groups.json has the English names.
A page is written only when all five areas are there: half a list would look like all of it.
"""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
AREAS = ('vpn', 'proxies', 'gateway', 'phone', 'system')
FIELDS = ('id', 'group', 'level', 'ru', 'en', 'what_ru', 'what_en', 'where', 'guide', 'guide_ok')
PAGE = 'docs/program/functions'
#: In the program, but not announced: our app for a television has not been released yet.
HOLD = {'vpn-android-tv'}
TEXT = {
    'en': dict(title='All functions', other='[Русский](functions.ru.md)', count='{count} functions of version {version}, taken from its code. First those for everybody, then those for experienced people.',
               simple='For everybody', expert='For experienced people'),
    'ru': dict(title='Все функции', other='[English](functions.md)', count='Функций в версии {version}: {count}, они собраны по коду программы. Сначала те, что нужны всем, потом для опытных.',
               simple='Для всех', expert='Для опытных'),
}


def load(folder):
    """{area: functions that work}. A list from outside has more fields and functions that are not in the program yet."""
    found = {}
    for area in AREAS:
        path = folder / f'{area}.json'
        if path.is_file():
            rows = json.loads(path.read_text(encoding='utf-8'))
            found[area] = [{key: row[key] for key in FIELDS} for row in rows
                           if row.get('state', 'works') == 'works' and row['id'] not in HOLD]
    return found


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


def render(code, areas, groups, version):
    text, rows = TEXT[code], [row for area in AREAS for row in areas[area]]
    blocks = [f'<!-- Generated. Edit packaging/functions/*.json and run python packaging/functions/build.py -->', f'# {text["title"]}', text['other'],
              text['count'].format(count=len(rows), version=version)]
    for level in ('simple', 'expert'):
        blocks.append(f'## {text[level]}')
        for group in dict.fromkeys(row['group'] for row in rows if row['level'] == level):
            lines = []
            for row in rows:
                if (row['group'], row['level']) == (group, level):
                    page = guide(row['guide'], code) if row['guide_ok'] else None
                    name = f'[{row[code]}]({"../" + page.relative_to(ROOT / "docs").as_posix()})' if page else row[code]
                    lines.append(f'- {name}. {row["what_" + code]}')
            blocks += [f'### {group if code == "ru" else groups[group]}', '\n'.join(lines)]
    return '\n\n'.join(blocks).replace('](../program/', '](') + '\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--take', type=Path, metavar='FOLDER')
    parser.add_argument('--missing', type=Path, metavar='FILE')
    args = parser.parse_args(argv)
    sys.path.insert(0, str(ROOT))
    from proxy_workbench.branding import PRODUCT_VERSION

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
    for code in TEXT:
        path, text = ROOT / (PAGE + ('.md' if code == 'en' else f'.{code}.md')), render(code, areas, groups, PRODUCT_VERSION)
        if not path.is_file() or path.read_text(encoding='utf-8') != text:
            stale.append(path.name)
            if not args.check:
                path.write_text(text, encoding='utf-8', newline='\n')
    print(('Run python packaging/functions/build.py: ' if args.check else 'Written: ') + ', '.join(stale) if stale else 'All pages are current')
    return 1 if args.check and stale else 0


if __name__ == '__main__':
    raise SystemExit(main())
