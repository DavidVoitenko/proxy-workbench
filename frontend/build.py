"""Assemble Desktop sources, preserving script scopes, markup and style order."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import os
import re
import sys
import tempfile


ROOT = Path(__file__).resolve().parent
DESTINATION = ROOT.parent / 'proxy_workbench' / 'ui'
CONTACTS_SOURCE = ROOT / 'contacts.json'
CONTACTS_PROGRAM = ROOT.parent / 'proxy_workbench' / 'base' / 'branding.py'
CONTACTS_SITE = ROOT.parent / 'docs' / '_data' / 'contacts.json'
BUNDLES = {'app': 'js', 'personal': 'js', 'providers': 'js', 'vpn-preview': 'js',
           'index': 'html', 'style': 'css'}
INCLUDE = {
    'js': re.compile(r'^ *(?:// @include ([a-z0-9-]+\.js)|// @catalog (en|ru)|// @(contacts))$'),
    'html': re.compile(r'^ *<!-- @include ([a-z0-9-]+\.html) -->$'),
    'css': re.compile(r'^ */\* @include ([a-z0-9-]+\.css) \*/$'),
}


def read(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'not a regular file: {path.name}')
    return path.read_text(encoding='utf-8')


def contacts(text):
    """The one list of ways to write to us. A wrong address would stand in every copy of the program."""
    data = json.loads(text)
    if (set(data) != {'mail', 'telegram', 'telegram_handle', 'github_discussions'}
            or not all(isinstance(value, str) for value in data.values())
            or data['mail'] and (len(data['mail']) > 254 or not re.fullmatch(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', data['mail']))
            or not re.fullmatch(r'https://t\.me/\w+', data['telegram']) or not re.fullmatch(r'@\w+', data['telegram_handle'])
            or not re.fullmatch(r'https://github\.com/[\w./-]+', data['github_discussions'])):
        raise ValueError('invalid contacts.json')
    return data


def with_contacts(program, data):
    for name, key in (('MAIL_ADDRESS', 'mail'), ('TELEGRAM_URL', 'telegram'), ('TELEGRAM_HANDLE', 'telegram_handle'),
                      ('DISCUSSIONS_URL', 'github_discussions')):
        program, count = re.subn(rf'(?m)^{name} = ".*"$', lambda _: f'{name} = "{data[key]}"', program)
        if count != 1:
            raise ValueError(f'{name} is not in branding.py')
    return program


def assemble(directory):
    """Expand a fixed list of siblings. Never evaluate code or load files by arbitrary path."""
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError(f'missing source directory: {directory.name}')
    extension = BUNDLES[directory.name]
    include = INCLUDE[extension]
    entry = 'entry.' + extension
    files = {path.name for path in directory.iterdir() if path.suffix in ('.js', '.mjs', '.html', '.css')}
    used = {entry}
    parts = []
    for line in read(directory / entry).splitlines(keepends=True):
        match = include.fullmatch(line.rstrip('\n'))
        if not match:
            if line.lstrip().startswith(('// @include', '// @catalog', '// @contacts', '<!-- @include', '/* @include')):
                raise ValueError(f'invalid directive in {directory.name}/{entry}')
            parts.append(line)
            continue
        if extension == 'js' and match[3] == 'contacts':
            # Single source of truth shared with backend, Android and tests.
            data = contacts(read(CONTACTS_SOURCE))
            parts.append(f'const PROJECT_CONTACTS = Object.freeze({json.dumps(data, ensure_ascii=True)});\n')
            continue
        filename = match[1]
        language = match[2] if extension == 'js' else None
        name = filename or f'{language}.mjs'
        if name in used:
            raise ValueError(f'repeated include: {directory.name}/{name}')
        used.add(name)
        content = read(directory / name)
        if not content.endswith('\n') or not content.strip():
            raise ValueError(f'empty or unterminated source: {name}')
        if any(include.fullmatch(part) for part in content.splitlines()):
            raise ValueError(f'nested include in {name}')
        if language:
            if not content.startswith('export default {\n') or not content.endswith('\n  };\n'):
                raise ValueError(f'expected one exported dictionary: {name}')
            suffix = ',\n' if language == 'en' else '\n'
            content = f'  {language}: ' + content[len('export default '):-2] + suffix
        parts.append(content)
    if unused := files - used:
        raise ValueError(f'unreferenced source in {directory.name}: {sorted(unused)}')
    return ''.join(parts)


def publish(target, content):
    """Only replace the requested tracked output after the complete file was written."""
    if target.is_symlink() or target.parent.is_symlink():
        raise ValueError(f'unsafe output path: {target.name}')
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


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='report stale outputs without writing (default)')
    mode.add_argument('--write', action='store_true', help='replace stale browser files with the assembled sources')
    parser.add_argument('--only', choices=BUNDLES, help='limit the operation to one named output')
    args = parser.parse_args()
    outputs = {}
    for bundle in (args.only,) if args.only else BUNDLES:
        target = DESTINATION / f'{bundle}.{BUNDLES[bundle]}'
        assembled = assemble(ROOT / bundle)
        if not target.exists() or read(target) != assembled:
            outputs[target] = assembled
    if not args.only and CONTACTS_SITE.parent.is_dir():
        raw_contacts = read(CONTACTS_SOURCE)
        if not CONTACTS_SITE.exists() or read(CONTACTS_SITE) != raw_contacts:
            outputs[CONTACTS_SITE] = raw_contacts
        program = read(CONTACTS_PROGRAM)
        written = with_contacts(program, contacts(raw_contacts))
        if written != program:
            outputs[CONTACTS_PROGRAM] = written
    for target, content in outputs.items():
        if args.write:
            publish(target, content)
        print('Updated' if args.write else 'Stale', target.name)
    if outputs and not args.write:
        print('Review your source changes and run python frontend/build.py --write', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        raise SystemExit(2) from None
