"""Audit the shipped UI message dictionaries offline, without executing JavaScript."""
import argparse
import ast
import json
from pathlib import Path
import re
import sys


UI = Path(__file__).resolve().parents[1] / 'proxy_workbench' / 'ui'
ENTRY = re.compile(r"""(?P<quote>['"])(?P<key>[\w.-]+)(?P=quote)\s*:\s*('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")\s*,?\s*(?://.*)?""")
FIELD = re.compile(r'\{([a-zA-Z0-9_]+)\}')


def dictionary(block, language):
    """The UI uses one quoted entry per line. Reject unfamiliar syntax rather than losing keys."""
    values, duplicates = {}, set()
    for line in block.splitlines():
        text = line.strip()
        if not text or text.startswith('//'):
            continue
        match = ENTRY.fullmatch(text)
        if not match:
            raise ValueError(f'{language}: expected a single quoted entry per line near {text[:60]!r}')
        name, literal = match[2], match[3]
        if name in values:
            duplicates.add(name)
        # Match JavaScript object literals: the final declaration is visible.
        values[name] = ast.literal_eval(literal)
    return values, sorted(duplicates)


def catalogs(ui):
    script = (ui / 'app.js').read_text(encoding='utf-8')
    messages = script.split('const messages = {', 1)[-1].split('\n};', 1)[0]
    builtins = dict(re.findall(r'^  ([a-z]+): \{\n(.*?)^  \},?$', messages, re.M | re.S))
    languages = re.search(r'const LANGS = \[(.*?)\];', script, re.S)
    codes = re.findall(r"code:\s*'([a-z]+)'", languages[1]) if languages else []
    if not {'en', 'ru'}.issubset(builtins.keys() & set(codes)) or len(codes) != len(set(codes)):
        raise ValueError('Check the messages and LANGS declarations in app.js')
    result = {}
    for code in codes:
        if code in builtins:
            block = builtins[code]
        else:
            path = ui / 'i18n' / f'{code}.js'
            if not path.is_file():
                result[code] = {}, []
                continue
            source = path.read_text(encoding='utf-8')
            match = re.search(r'const dict = \{\n(.*?)^  \};', source, re.M | re.S)
            if not match or f').{code} = dict;' not in source:
                raise ValueError(f'{path.name}: check the dict declaration and language registration')
            block = match[1]
        result[code] = dictionary(block, code)
    if not result['en'][0]:
        raise ValueError('English reference dictionary is empty')
    return result


def audit(ui=UI):
    data = catalogs(ui)
    english = data['en'][0]
    fields = {key: set(FIELD.findall(value)) for key, value in english.items()}
    locales = {}
    for code, (entries, duplicates) in data.items():
        missing = sorted(key for key in english if not entries.get(key, '').strip())
        mismatched = sorted(key for key in english.keys() & entries.keys()
                            if entries[key].strip() and set(FIELD.findall(entries[key])) != fields[key])
        present = len(english) - len(missing)
        locales[code] = dict(present=present, percent=round(100 * present / len(english), 2),
                             missing=missing, placeholder_mismatches=mismatched,
                             extra=sorted(entries.keys() - english.keys()), duplicates=duplicates)
    return dict(reference='en', total=len(english), locales=locales)


def report_text(report, summary=False):
    yield 'UI dictionary coverage (nonblank keys only, before English fallback)'
    yield 'Lang  Present      Coverage  Missing  Placeholder differences  Extra  Duplicates'
    for code, row in report['locales'].items():
        yield (f"{code:4} {row['present']:5}/{report['total']:<5} {row['percent']:8.2f}%"
               f" {len(row['missing']):8} {len(row['placeholder_mismatches']):24}"
               f" {len(row['extra']):6} {len(row['duplicates']):11}")
    if summary:
        return
    # Several packs currently lack the same keys. Print each distinct list once.
    for field in ('missing', 'placeholder_mismatches', 'extra', 'duplicates'):
        groups = {}
        for code, row in report['locales'].items():
            if row[field]:
                groups.setdefault(tuple(row[field]), []).append(code)
        for keys, langs in groups.items():
            yield f"\n{', '.join(langs)} - {field.replace('_', ' ')} ({len(keys)})"
            yield from keys


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language', help='show only this language code')
    formats = parser.add_mutually_exclusive_group()
    formats.add_argument('--json', action='store_true', help='emit the full report as JSON')
    formats.add_argument('--summary', action='store_true', help='omit key lists')
    parser.add_argument('--strict', action='store_true',
                        help='exit 1 for missing, blank, duplicate or extra keys and placeholder differences')
    args = parser.parse_args(argv)
    try:
        report = audit()
    except (OSError, ValueError, SyntaxError) as error:
        parser.error(str(error))
    if args.language:
        if args.language not in report['locales']:
            parser.error('unknown language code: ' + args.language)
        report['locales'] = {args.language: report['locales'][args.language]}
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print('\n'.join(report_text(report, args.summary)))
    return int(args.strict and any(row['missing'] or row['placeholder_mismatches'] or row['extra'] or row['duplicates']
                                   for row in report['locales'].values()))


if __name__ == '__main__':
    sys.exit(main())
