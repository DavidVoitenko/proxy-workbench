"""Audit the shipped UI message dictionaries offline, without executing JavaScript."""
import argparse
import ast
import base64
import json
from pathlib import Path
import re
import sys
import zlib


UI = Path(__file__).resolve().parents[1] / 'proxy_workbench' / 'ui'
ENTRY = re.compile(r"""(?P<quote>['"])(?P<key>[\w.-]+)(?P=quote)\s*:\s*('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")\s*,?\s*(?://.*)?""")
FIELD = re.compile(r'\{([a-zA-Z0-9_]+)\}')
LANG_ENTRY = re.compile(r'\{([^}]*)\}')
LANG_CODE = re.compile(r"code:\s*'([a-z]+)'")
LANG_PARTIAL = re.compile(r'\bpartial:\s*true\b')
PACKED_FIELD = re.compile(r"""^\s*(\w+):\s*('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|\d+)\s*,?\s*$""")
MAX_DECOMPRESSED_BYTES = 16 * 1024 * 1024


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


def _decode_packed(block, code, filename):
    fields = {}
    for line in block.splitlines():
        text = line.strip()
        if not text or text.startswith('//'):
            continue
        match = PACKED_FIELD.fullmatch(text)
        if not match:
            raise ValueError(f'{filename}: unexpected packed field near {text[:60]!r}')
        fields[match[1]] = ast.literal_eval(match[2])
    if fields.get('v') != 1 or fields.get('enc') != 'deflate-raw+base64' or not isinstance(fields.get('data'), str):
        raise ValueError(f'{filename}: unsupported packed dictionary format for {code}')
    fmt = fields.get('format', 'grouped')
    if fmt not in ('grouped', 'flat', 'columns', 'joined'):
        raise ValueError(f'{filename}: unknown packed layout {fmt!r} for {code}')
    try:
        compressed = base64.b64decode(fields['data'], validate=True)
        decompressor = zlib.decompressobj(-15)
        raw = decompressor.decompress(compressed, MAX_DECOMPRESSED_BYTES + 1)
        if len(raw) > MAX_DECOMPRESSED_BYTES or decompressor.unconsumed_tail:
            raise ValueError(f'{filename}: packed dictionary exceeds {MAX_DECOMPRESSED_BYTES} bytes')
        raw += decompressor.flush()
        if len(raw) > MAX_DECOMPRESSED_BYTES:
            raise ValueError(f'{filename}: packed dictionary exceeds {MAX_DECOMPRESSED_BYTES} bytes')
        data = json.loads(raw.decode('utf-8'))
    except (ValueError, zlib.error, UnicodeDecodeError) as error:
        raise ValueError(f'{filename}: invalid packed dictionary for {code}: {error}') from error
    if fmt == 'joined':
        if not isinstance(data, list) or len(data) != 2 or not all(isinstance(part, str) for part in data):
            raise ValueError(f'{filename}: invalid joined columns for {code}')
        data, fmt = [part.split('\x7f') for part in data], 'columns'
    if fmt == 'columns':
        if not isinstance(data, list) or len(data) != 2 or not all(isinstance(part, list) for part in data):
            raise ValueError(f'{filename}: invalid columns for {code}')
        groups, texts = data
        if len(texts) > 65536:
            raise ValueError(f'{filename}: too many translations for {code}')
        values, duplicates = {}, set()
        at = 0
        for group in groups:
            if not isinstance(group, str) or len(group) > 65536 or ' ' not in group:
                raise ValueError(f'{filename}: invalid key group for {code}')
            prefix, *leaves = group.split(' ')
            for leaf in leaves:
                if not leaf or len(prefix) + len(leaf) > 256 or at >= len(texts) or not isinstance(texts[at], str):
                    raise ValueError(f'{filename}: invalid column entry for {code}')
                key = f'{prefix}.{leaf}' if prefix else leaf
                if key in values:
                    duplicates.add(key)
                values[key] = texts[at]
                at += 1
        if at != len(texts):
            raise ValueError(f'{filename}: mismatched column lengths for {code}')
        return values, sorted(duplicates)
    if not isinstance(data, dict):
        raise ValueError(f'{filename}: expected object inside packed dictionary for {code}')
    if fmt == 'flat':
        values = {}
        for key, value in data.items():
            if not isinstance(key, str) or not isinstance(value, str):
                raise ValueError(f'{filename}: invalid entry in flat packed dictionary for {code}')
            values[key] = value
        return values, []
    values = {}
    duplicates = set()
    for prefix, group in data.items():
        if not isinstance(prefix, str) or not isinstance(group, dict):
            raise ValueError(f'{filename}: invalid group in packed dictionary for {code}')
        for leaf, value in group.items():
            if not isinstance(leaf, str) or not isinstance(value, str):
                raise ValueError(f'{filename}: invalid leaf entry in packed dictionary for {code}')
            key = f'{prefix}.{leaf}' if prefix else leaf
            if key in values:
                duplicates.add(key)
            values[key] = value
    return values, sorted(duplicates)


def read_pack(path, code):
    """Read either a plain `const dict` pack or a compressed `const packed` pack."""
    source = path.read_text(encoding='utf-8')
    plain = re.search(r'const dict = \{\n(.*?)^  \};', source, re.M | re.S)
    if plain:
        if f').{code} = dict;' not in source:
            raise ValueError(f'{path.name}: check the dict declaration and language registration')
        return dictionary(plain[1], code)
    packed = re.search(r'const packed = \{\n(.*?)^  \};', source, re.M | re.S)
    if packed:
        if f').{code} = packed;' not in source:
            raise ValueError(f'{path.name}: check the packed declaration and language registration')
        return _decode_packed(packed[1], code, path.name)
    raise ValueError(f'{path.name}: check the dict declaration and language registration')


def _parse_langs(ui):
    script = (ui / 'app.js').read_text(encoding='utf-8')
    messages = script.split('const messages = {', 1)[-1].split('\n};', 1)[0]
    builtins = dict(re.findall(r'^  ([a-z]+): \{\n(.*?)^  \},?$', messages, re.M | re.S))
    languages = re.search(r'const LANGS = \[(.*?)\];', script, re.S)
    entries = []
    if languages:
        for obj in LANG_ENTRY.findall(languages[1]):
            match = LANG_CODE.search(obj)
            if match:
                entries.append((match[1], bool(LANG_PARTIAL.search(obj))))
    codes = [code for code, _ in entries]
    if not {'en', 'ru'}.issubset(builtins.keys() & set(codes)) or len(codes) != len(set(codes)):
        raise ValueError('Check the messages and LANGS declarations in app.js')
    return builtins, entries


def language_statuses(ui=UI):
    _, entries = _parse_langs(ui)
    return {code: ('partial' if is_partial else 'complete') for code, is_partial in entries}


def catalogs(ui=UI, *, include_partial=False):
    builtins, entries = _parse_langs(ui)
    result = {}
    for code, is_partial in entries:
        if is_partial and not include_partial:
            continue
        if code in builtins:
            result[code] = dictionary(builtins[code], code)
        else:
            path = ui / 'i18n' / f'{code}.js'
            if not path.is_file():
                result[code] = {}, []
                continue
            result[code] = read_pack(path, code)
    if not result['en'][0]:
        raise ValueError('English reference dictionary is empty')
    return result


def audit(ui=UI, *, include_partial=True):
    statuses = language_statuses(ui)
    data = catalogs(ui, include_partial=include_partial)
    english = data['en'][0]
    fields = {key: set(FIELD.findall(value)) for key, value in english.items()}
    locales = {}
    for code, (entries, duplicates) in data.items():
        missing = sorted(key for key in english if not entries.get(key, '').strip())
        mismatched = sorted(key for key in english.keys() & entries.keys()
                            if entries[key].strip() and set(FIELD.findall(entries[key])) != fields[key])
        present = len(english) - len(missing)
        locales[code] = dict(status=statuses.get(code, 'complete'), present=present,
                             percent=round(100 * present / len(english), 2),
                             missing=missing, placeholder_mismatches=mismatched,
                             extra=sorted(entries.keys() - english.keys()), duplicates=duplicates)
    return dict(reference='en', total=len(english), locales=locales)


def report_text(report, summary=False):
    yield 'UI dictionary coverage (nonblank keys only, before English fallback)'
    yield 'Lang  Status    Present      Coverage  Missing  Placeholder differences  Extra  Duplicates'
    for code, row in report['locales'].items():
        status = row.get('status', 'complete')
        yield (f"{code:4} {status:9} {row['present']:5}/{report['total']:<5} {row['percent']:8.2f}%"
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


def main(argv=None, *, ui=UI):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--language', help='show only this language code')
    parser.add_argument('--complete-only', action='store_true', help='skip partial languages awaiting translation')
    formats = parser.add_mutually_exclusive_group()
    formats.add_argument('--json', action='store_true', help='emit the full report as JSON')
    formats.add_argument('--summary', action='store_true', help='omit key lists')
    parser.add_argument('--strict', action='store_true',
                        help='exit 1 for missing, blank, duplicate or extra keys and placeholder differences')
    args = parser.parse_args(argv)
    try:
        report = audit(ui, include_partial=not args.complete_only)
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
    if not args.strict:
        return 0
    if args.language:
        failed = any(row['missing'] or row['placeholder_mismatches'] or row['extra'] or row['duplicates']
                     for row in report['locales'].values())
    else:
        failed = any(
            row['placeholder_mismatches'] or row['extra'] or row['duplicates']
            or (row.get('status', 'complete') == 'complete' and row['missing'])
            for row in report['locales'].values()
        )
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
