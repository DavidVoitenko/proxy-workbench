"""List the largest handwritten modules in the current Git checkout."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
SOURCES = {'proxy_workbench', 'native', 'frontend', 'packaging', 'integrations', 'examples'}
EXTENSIONS = frozenset('''.py .js .mjs .cjs .ts .tsx .css .html .java .kt .kts .swift
                         .go .rs .c .h .cpp .cs .ps1 .rb .cmd .bat .sh .zsh .lua .sql
                         .init .iss .spec'''.split())
OUTPUTS = {'app.js', 'providers.js', 'personal.js', 'vpn-preview.js', 'index.html', 'style.css'}


def handwritten(path: Path) -> bool:
    if len(path.parts) > 1 and path.parts[0] not in SOURCES:
        return False
    if path.parts[:3] == ('proxy_workbench', 'ui', 'i18n'):
        return False
    if path.parent == Path('frontend/app') and path.name in {'en.mjs', 'ru.mjs'}:
        return False
    if path.parent == Path('proxy_workbench/ui') and path.name in OUTPUTS:
        return False
    if 'tests' in path.parts or 'testdata' in path.parts or path.name.endswith('_test.go'):
        return False
    return (path.suffix.lower() in EXTENSIONS or path.name in {'Makefile', 'Dockerfile', 'Containerfile'}
            or path.parent == Path('packaging/vm_lab') and not path.suffix)


def sizes():
    files = subprocess.check_output(['git', 'ls-files', '-z', '--deduplicate'], cwd=ROOT)
    for raw in files.split(b'\0'):
        if not raw:
            continue
        path = Path(raw.decode('utf-8'))
        if not handwritten(path):
            continue
        source = ROOT / path
        if source.is_symlink() or source.resolve() != source or not source.is_file():
            raise ValueError(f'expected a tracked source file at {path}')
        with source.open('rb') as stream:
            yield sum(1 for _ in stream), path.as_posix()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit', type=int, help='list every module above this line count and exit 1 if any')
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error('expected a positive line count')
    try:
        rows = sorted(sizes(), key=lambda row: (-row[0], row[1]))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
    if not rows:
        parser.error('no tracked sources found')
    print(f'{len(rows)} tracked source files')
    selected = rows[:10] if args.limit is None else [row for row in rows if row[0] > args.limit]
    for count, name in selected:
        print(f'{count:6}  {name}')
    if args.limit is not None:
        print(f'{len(selected)} above {args.limit} lines')
        return int(bool(selected))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
