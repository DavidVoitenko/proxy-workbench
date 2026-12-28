"""Split missing UI translation keys into JSON chunks and assemble validated packs."""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
from runpy import run_path
import sys
import tempfile
import zlib


ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / 'proxy_workbench' / 'ui'
LOCALE_TOOL = run_path(str(Path(__file__).resolve().parent / 'locale_coverage.py'))
FIELD = re.compile(r'\{([a-zA-Z0-9_]+)\}')
LANG_RE = re.compile(r'^[a-z]{2,3}$')
LANG_NAME_RE = re.compile(r"\{[^}]*code:\s*'([a-z]+)'[^}]*name:\s*'([^']+)'[^}]*\}")
FORBIDDEN_BIDI = re.compile(r'[\x00\x7f\u202a-\u202e\u2066-\u2069]')
DANGEROUS_HTML = re.compile(r'<\s*/?\s*(?:script|style|iframe|object|embed|svg|img|link|meta)\b|\bon\w+\s*=|javascript\s*:', re.I)
MAX_INPUT_BYTES = 10 * 1024 * 1024
MAX_CHUNK_SIZE = 5000
AUTO_COMPRESS_THRESHOLD = 150_000
INSTALLER_LIMIT_MB = 4.0
ORIGINAL_PACKS = frozenset('uk de es fr pt it pl tr zh ja'.split())


class _TagCollector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.tags = []
        self.bad = False

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag.lower())
        if attrs:
            self.bad = True

    def handle_startendtag(self, tag, attrs):
        self.tags.append(tag.lower())
        if attrs:
            self.bad = True

    def handle_endtag(self, tag):
        self.tags.append('/' + tag.lower())


def _extract_tags(text):
    collector = _TagCollector()
    collector.feed(text)
    collector.close()
    return Counter(collector.tags), collector.bad


def _assert_regular_file(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'not a regular file: {path}')


def _assert_safe_dir(path):
    if path.is_symlink():
        raise ValueError(f'refusing symlink directory: {path}')


def _lang_metadata(ui):
    app_js = ui / 'app.js'
    _assert_regular_file(app_js)
    script = app_js.read_text(encoding='utf-8')
    match = re.search(r'const LANGS = \[(.*?)\];', script, re.S)
    if not match:
        raise ValueError('LANGS declaration not found in app.js')
    names = {code: name for code, name in LANG_NAME_RE.findall(match[1])}
    statuses = LOCALE_TOOL['language_statuses'](ui)
    return names, statuses


def _validate_lang_code(code, statuses, *, allow_builtin=False):
    if not LANG_RE.fullmatch(code or ''):
        raise ValueError(f'invalid language code: {code!r}')
    if code not in statuses:
        raise ValueError(f'unknown language code: {code}')
    if not allow_builtin and code in ('en', 'ru'):
        raise ValueError(f'language {code!r} is built into app.js; edit frontend/app/{code}.mjs directly')


def _atomic_write(target, content):
    if target.is_symlink() or target.parent.is_symlink():
        raise ValueError(f'unsafe output path: {target}')
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as out:
            temporary = Path(out.name)
            out.write(content.encode('utf-8'))
        temporary.chmod(0o644)
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def validate_entry(key, translated, en_val):
    """Return a list of validation error strings for one translated entry."""
    errors = []
    if not isinstance(translated, str):
        return [f'{key}: translation must be a string']
    if not translated.strip():
        return [f'{key}: translation is empty or whitespace']
    if FORBIDDEN_BIDI.search(translated):
        errors.append(f'{key}: contains NUL or forbidden bidi override control character')
    en_fields = set(FIELD.findall(en_val))
    tr_fields = set(FIELD.findall(translated))
    if tr_fields != en_fields:
        errors.append(f'{key}: placeholder mismatch (expected {sorted(en_fields)}, got {sorted(tr_fields)})')
    if DANGEROUS_HTML.search(translated):
        errors.append(f'{key}: contains disallowed HTML tag or attribute')
    en_tags, _ = _extract_tags(en_val)
    tr_tags, tr_has_attrs = _extract_tags(translated)
    if tr_has_attrs or tr_tags != en_tags:
        errors.append(f'{key}: HTML tag mismatch (expected {dict(en_tags)}, got {dict(tr_tags)})')
    max_len = max(len(en_val) * 4 + 60, 120)
    if len(translated) > max_len:
        errors.append(f'{key}: translation too long ({len(translated)} > {max_len})')
    if len(en_val) >= 20 and len(translated.strip()) < 2:
        errors.append(f'{key}: translation unexpectedly short for reference length {len(en_val)}')
    return errors


def _js_quote(text):
    return json.dumps(text, ensure_ascii=False)


def render_plain(code, entries):
    lines = ['(function () {', '  const dict = {']
    for key, value in entries.items():
        lines.append(f'    {_js_quote(key)}: {_js_quote(value)},')
    lines.append('  };')
    lines.append(f'  (window.__PW_LANGS = window.__PW_LANGS || {{}}).{code} = dict;')
    lines.append('})();')
    return '\n'.join(lines) + '\n'


def render_compressed(code, entries):
    grouped = {}
    for key in sorted(entries):
        parts = key.split('.')
        prefix = '.'.join(parts[:-1]) if len(parts) > 1 else ''
        leaf = parts[-1]
        grouped.setdefault(prefix, {})[leaf] = entries[key]
    # Keep keys and translations in separate columns so DEFLATE can reuse nearby words. One separator that
    # no text may hold takes less room than the quotes and commas of twelve thousand strings.
    groups = [' '.join((prefix, *group)) for prefix, group in grouped.items()]
    values = [value for group in grouped.values() for value in group.values()]
    if any('\x7f' in part for part in (*groups, *values)):
        raise ValueError(f'{code}: the separator of a language pack is inside a translation')
    raw = json.dumps(['\x7f'.join(groups), '\x7f'.join(values)], ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    deflated = zlib.compress(raw, 9)[2:-4]
    encoded = base64.b64encode(deflated).decode('ascii')
    return (
        '(function () {\n'
        '  const packed = {\n'
        "    v: 1,\n"
        "    enc: 'deflate-raw+base64',\n"
        "    format: 'joined',\n"
        f"    data: '{encoded}',\n"
        '  };\n'
        f'  (window.__PW_LANGS_PACKED = window.__PW_LANGS_PACKED || {{}}).{code} = packed;\n'
        '})();\n'
    )


def _extract_value(key, item, code):
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        for field in ('translation', code, 'text', 'value'):
            if field in item and isinstance(item[field], str):
                return item[field]
        raise ValueError(f'{key}: object entry must include a string "translation" field')
    raise ValueError(f'{key}: unsupported entry type {type(item).__name__}')


def cmd_split(args):
    ui = Path(args.ui)
    _, statuses = _lang_metadata(ui)
    _validate_lang_code(args.lang, statuses)
    if not 1 <= args.chunk_size <= MAX_CHUNK_SIZE:
        raise ValueError(f'chunk size must be between 1 and {MAX_CHUNK_SIZE}')
    out_dir = Path(args.out_dir)
    _assert_safe_dir(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data = LOCALE_TOOL['catalogs'](ui, include_partial=True)
    en = data['en'][0]
    ru = data['ru'][0]
    existing = data.get(args.lang, ({}, []))[0]
    missing = [key for key in en if not existing.get(key, '').strip()]
    chunks = []
    for index in range(0, len(missing), args.chunk_size):
        part = missing[index:index + args.chunk_size]
        number = index // args.chunk_size + 1
        name = f'chunk-{number:03d}.json'
        payload = {key: {'en': en[key], 'ru': ru.get(key, '')} for key in part}
        _atomic_write(out_dir / name, json.dumps(payload, ensure_ascii=False, indent=2) + '\n')
        chunks.append({'file': name, 'count': len(part), 'first': part[0], 'last': part[-1]})
    manifest = {
        'language': args.lang,
        'total_keys': len(en),
        'existing_keys': len(en) - len(missing),
        'missing_keys': len(missing),
        'chunk_size': args.chunk_size,
        'chunks': chunks,
    }
    _atomic_write(out_dir / 'manifest.json', json.dumps(manifest, ensure_ascii=False, indent=2) + '\n')
    print(f'Split {args.lang}: {len(missing)} missing keys into {len(chunks)} chunk(s) in {out_dir}')
    return 0


def _collect_input_files(inputs):
    files = []
    for raw in inputs:
        path = Path(raw)
        if path.is_symlink():
            raise ValueError(f'refusing symlink input: {path}')
        if path.is_dir():
            for child in sorted(path.glob('*.json')):
                if child.name == 'manifest.json':
                    continue
                _assert_regular_file(child)
                files.append(child)
        else:
            _assert_regular_file(path)
            files.append(path)
    if not files:
        raise ValueError('no input JSON files found')
    return files


def cmd_assemble(args):
    ui = Path(args.ui)
    _, statuses = _lang_metadata(ui)
    _validate_lang_code(args.lang, statuses)
    data = LOCALE_TOOL['catalogs'](ui, include_partial=True)
    en = data['en'][0]
    existing = dict(data.get(args.lang, ({}, []))[0])
    files = _collect_input_files(args.inputs)
    incoming = {}
    errors = []
    for path in files:
        size = path.stat().st_size
        if size > MAX_INPUT_BYTES:
            raise ValueError(f'{path.name}: file too large ({size} > {MAX_INPUT_BYTES} bytes)')
        payload = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(payload, dict):
            raise ValueError(f'{path.name}: expected a JSON object at top level')
        for key, item in payload.items():
            if not isinstance(key, str) or key not in en:
                errors.append(f'{path.name}: unknown key {key!r}')
                continue
            try:
                value = _extract_value(key, item, args.lang)
            except ValueError as exc:
                errors.append(f'{path.name}: {exc}')
                continue
            if key in incoming and incoming[key] != value:
                errors.append(f'{path.name}: conflicting duplicate translation for {key!r}')
                continue
            entry_errors = validate_entry(key, value, en[key])
            if entry_errors:
                errors.extend(f'{path.name}: {msg}' for msg in entry_errors)
                continue
            incoming[key] = value
    if errors:
        for err in errors[:50]:
            print(err, file=sys.stderr)
        if len(errors) > 50:
            print(f'... and {len(errors) - 50} more error(s)', file=sys.stderr)
        return 1
    merged = {**existing, **incoming}
    # Full packs must explicitly include even identical terms (Tor, IPv6, units).
    if not args.keep_english_duplicates and not en.keys() <= merged.keys():
        merged = {
            key: value for key, value in merged.items()
            if key == 'lang.currentName' or value != en.get(key)
        }
    ordered = {key: merged[key] for key in en if key in merged}
    plain = render_plain(args.lang, ordered)
    use_compressed = (
        args.format == 'compressed'
        or (args.format == 'auto' and len(plain.encode('utf-8')) > AUTO_COMPRESS_THRESHOLD)
    )
    output = render_compressed(args.lang, ordered) if use_compressed else plain
    target = ui / 'i18n' / f'{args.lang}.js'
    mode = 'compressed' if use_compressed else 'plain'
    if args.check_only:
        print(f'Checked {args.lang}: {len(incoming)} incoming, {len(ordered)} total ({mode}, {len(output.encode("utf-8"))} bytes)')
        return 0
    _atomic_write(target, output)
    # Round-trip verify with the offline reader used by tests and CI.
    parsed, duplicates = LOCALE_TOOL['read_pack'](target, args.lang)
    if duplicates or parsed != ordered:
        raise ValueError(f'{target.name}: round-trip verification failed')
    print(f'Wrote {target}: {len(ordered)} keys ({mode}, {len(output.encode("utf-8"))} bytes)')
    return 0


def cmd_init(args):
    ui = Path(args.ui)
    names, statuses = _lang_metadata(ui)
    created = 0
    for code, status in statuses.items():
        if code in ('en', 'ru'):
            continue
        target = ui / 'i18n' / f'{code}.js'
        if target.exists():
            continue
        output = render_plain(code, {'lang.currentName': names[code]})
        _atomic_write(target, output)
        created += 1
        print(f'Created starter pack {target.name} ({names[code]}, {status})')
    if not created:
        print('All language packs already exist')
    return 0


def cmd_size_report(args):
    ui = Path(args.ui)
    statuses = LOCALE_TOOL['language_statuses'](ui)
    shipped_raw = shipped_gz = new_raw = new_gz = 0
    for code in statuses:
        if code in ('en', 'ru'):
            continue
        path = ui / 'i18n' / f'{code}.js'
        _assert_regular_file(path)
        raw = path.read_bytes()
        gz = len(zlib.compress(raw, 9))
        if code not in ORIGINAL_PACKS:
            new_raw += len(raw)
            new_gz += gz
        else:
            shipped_raw += len(raw)
            shipped_gz += gz
    limit_bytes = int(args.limit_mb * 1024 * 1024)
    print(f'Shipped 10 packs: raw={shipped_raw / 1024 / 1024:.2f} MB, zlib={shipped_gz / 1024 / 1024:.2f} MB')
    print(f'New 12 packs:     raw={new_raw / 1024 / 1024:.2f} MB, zlib={new_gz / 1024 / 1024:.2f} MB (limit {args.limit_mb:.2f} MB)')
    return int(new_raw > limit_bytes)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)

    split_p = sub.add_parser('split', help='split missing keys into JSON chunks')
    split_p.add_argument('lang')
    split_p.add_argument('--out-dir', required=True)
    split_p.add_argument('--chunk-size', type=int, default=500)
    split_p.add_argument('--ui', default=str(UI))
    split_p.set_defaults(func=cmd_split)

    asm_p = sub.add_parser('assemble', help='validate and assemble translated JSON chunks into ui/i18n/<lang>.js')
    asm_p.add_argument('lang')
    asm_p.add_argument('inputs', nargs='+')
    asm_p.add_argument('--ui', default=str(UI))
    asm_p.add_argument('--format', choices=('auto', 'plain', 'compressed'), default='auto')
    asm_p.add_argument('--keep-english-duplicates', action='store_true')
    asm_p.add_argument('--check-only', action='store_true')
    asm_p.set_defaults(func=cmd_assemble)

    init_p = sub.add_parser('init', help='create starter packs for missing non-builtin languages')
    init_p.add_argument('--ui', default=str(UI))
    init_p.set_defaults(func=cmd_init)

    size_p = sub.add_parser('size-report', help='report raw and compressed sizes of UI language packs')
    size_p.add_argument('--ui', default=str(UI))
    size_p.add_argument('--limit-mb', type=float, default=INSTALLER_LIMIT_MB)
    size_p.set_defaults(func=cmd_size_report)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        print(f'error: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
