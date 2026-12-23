"""Write THIRD_PARTY_NOTICES.txt of a package from what is really inside, and stop when a part has no known license.

    python packaging/notices.py python [--out FILE]                         the libraries of this Python, for a look
    python packaging/notices.py android --binary libowned.so --out FILE     the libraries inside the engine of the phone
    python packaging/notices.py core ARCHIVE... [--check]                   the libraries inside Mihomo, for licences/mihomo.txt

The builds call `frozen` (a spec of PyInstaller), `appimage` and `android` themselves. Nobody keeps a list by hand: each file
that PyInstaller has collected leads to the package that installed it, and each Go library stands in the finished program.
The texts are those that the parts bring along. `licences/` holds only what they do not bring.

A new library needs nothing here when it says what its licence is and that licence is in ALLOWED. Otherwise the build stops
with its name. Read its licence first, then add it below.
"""
from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass, field
import gzip
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import sysconfig
import zipfile

ROOT = Path(__file__).resolve().parents[1]
TEXTS = Path(__file__).resolve().parent / 'licences'
GPL = ROOT / 'native' / 'android-vpn' / 'LICENSE'
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.base import licences         # noqa: E402
from proxy_workbench.base.branding import PRODUCT_VERSION        # noqa: E402


class LicenceError(Exception):
    """A part whose licence is unknown, or does not fit into this package."""


#: Conditions that a notice fulfils.
FREE = {'MIT', 'MIT-0', 'MIT-CMU', 'BSD-2-Clause', 'BSD-3-Clause', 'ISC', '0BSD', 'Apache-2.0', 'Zlib', 'bzip2-1.0.6', 'PSF-2.0',
        'Python-2.0', 'X11-distribute-modifications-variant', 'Unlicense', 'CC0-1.0', 'Unicode-3.0', 'blessing', 'BSL-1.0',
        'Apache-2.0 WITH LLVM-exception', 'GPL-3.0-or-later WITH GCC-exception-3.1'}
#: Those that also want the source of the part itself. Each such part is unchanged and names its source.
SHARED = {'MPL-2.0', 'LGPL-2.1-or-later', 'LGPL-3.0-or-later', 'LGPL-3.0-only'}
ALLOWED = {
    # The programs for a computer are ours under AGPL-3.0-only. A library under an incompatible GPL license inside them would change that.
    'desktop': FREE | SHARED | {'LicenseRef-PyInstaller-exception', 'LicenseRef-Microsoft-Visual-Cpp-Runtime', 'LicenseRef-Inno-Setup'},
    # The Android app is under the GPL-3.0 as a whole.
    'gpl': FREE | SHARED | {'GPL-3.0-only', 'GPL-3.0-or-later', 'GPL-2.0-or-later'},
}


@dataclass
class Part:
    name: str
    version: str
    licence: str
    source: str
    texts: list = field(default_factory=list)
    note: str = ''


# ---- What the parts do not say themselves ---------------------------------------------------------------------------

#: Libraries of the system or of Python that PyInstaller copies: name of the file -> name, licence, source, text.
SYSTEM = [
    (r'lib(?:ssl|crypto)\b', 'OpenSSL', 'Apache-2.0', 'https://github.com/openssl/openssl', 'Apache-2.0'),
    (r'(?:lib)?sqlite3\b', 'SQLite', 'blessing', 'https://www.sqlite.org', 'sqlite'),
    (r'(?:lib)?ffi\b', 'libffi', 'MIT', 'https://github.com/libffi/libffi', 'libffi'),
    (r'libmpdec\b', 'mpdecimal', 'BSD-2-Clause', 'https://www.bytereef.org/mpdecimal/', 'mpdecimal'),
    (r'liblzma\b', 'XZ Utils (liblzma)', '0BSD', 'https://github.com/tukaani-project/xz', 'xz'),
    (r'(?:lib)?zstd\b', 'Zstandard', 'BSD-3-Clause', 'https://github.com/facebook/zstd', 'zstd'),
    (r'libbz2\b', 'bzip2', 'bzip2-1.0.6', 'https://sourceware.org/bzip2/', 'bzip2'),
    (r'(?:libz|zlib1?)\b', 'zlib', 'Zlib', 'https://github.com/madler/zlib', 'zlib'),
    (r'libexpat\b', 'Expat', 'MIT', 'https://github.com/libexpat/libexpat', 'expat'),
    (r'libb2\b', 'libb2', 'CC0-1.0', 'https://github.com/BLAKE2/libb2', 'libb2'),
    (r'libuuid\b', 'libuuid', 'BSD-3-Clause', 'https://github.com/util-linux/util-linux', 'libuuid'),
    (r'lib(?:ncurses|tinfo|panel|form|menu)w?\b', 'ncurses', 'X11-distribute-modifications-variant',
     'https://invisible-island.net/ncurses/', 'ncurses'),
    (r'libintl\b', 'GNU gettext (libintl)', 'LGPL-2.1-or-later', 'https://git.savannah.gnu.org/cgit/gettext.git', 'LGPL-2.1'),
    # The exception lets a program under any licence bring them. The libraries themselves stay under the GPL.
    (r'lib(?:gcc_s|stdc\+\+)', 'GCC run-time libraries', 'GPL-3.0-or-later WITH GCC-exception-3.1', 'https://gcc.gnu.org/git/gcc.git',
     'gcc-exception GPL-3.0'),
    (r'(?:vcruntime|msvcp|concrt|ucrtbase|api-ms-win)[-\w]*', 'Microsoft Visual C++ Runtime',
     'LicenseRef-Microsoft-Visual-Cpp-Runtime', 'https://visualstudio.microsoft.com/license-terms/', None),
    (r'(?:lib)?python3?[\d.]*t?\b|python$', '', '', '', None),       # The interpreter, which has a part of its own.
]
#: They look like the others and are under the GPL. Our program does not need them, so a build with them is a mistake.
REFUSED = {r'libreadline\b': 'GNU Readline', r'libgdbm\w*\b': 'GNU dbm', r'libdb-?\d': 'Berkeley DB', r'libhistory\b': 'GNU Readline'}
#: Python packages: what the metadata leaves open. `files` are texts of `licences/`, `inside` native parts without a file of their own.
PYTHON = {
    'pyinstaller': dict(licence='LicenseRef-PyInstaller-exception', note=(
        'Its start program and helpers are in the package. An exception of the GPL-2.0-or-later lets everybody pass such a '
        'combination on under any terms. The run-time hooks are under the Apache License 2.0.'), files=['Apache-2.0']),
    'pyinstaller-hooks-contrib': dict(licence='Apache-2.0', note='Only its run-time hooks are in the package.'),
    'pystray': dict(licence='LGPL-3.0-or-later', files=['LGPL-3.0', 'GPL-3.0'], note=(
        'The icon beside the clock on Windows. The library is unchanged. You may put another version of it into the program: '
        'the source of the program and the way to build it are public, see docs/program/licences.md.')),
    'certifi': dict(note='The file cacert.pem is unchanged. The source is at the address above.'),
    'cffi': dict(inside=['libffi']),
    'cryptography': dict(sbom=True, files=['rust-crates'], inside=['OpenSSL']),
    'pillow': dict(note='Its license also has the texts of the picture libraries that are compiled into it.'),
    'tzdata': dict(licence='Apache-2.0', note='The time zone database itself is in the public domain.'),
    'jaraco-classes': dict(licence='MIT'),
    'socksio': dict(licence='MIT'),
}
#: Go libraries.
GO = {
    'github.com/rasky/go-lzo': dict(licence='GPL-2.0-or-later', note=(
        'The author took over the license of the original LZO by Markus F.X.J. Oberhumer, which is the GPL version 2 or any later '
        'version: https://www.oberhumer.com/opensource/lzo/')),
}
#: Folders of a Go library that are not compiled into another program. Their logos and tests have conditions of their own.
_ASIDE = {'assets', 'build', 'cmd', 'docs', 'example', 'examples', 'test', 'testdata', 'tests'}
_INSTALLED = re.compile(r'[\\/](?:site|dist)-packages[\\/]')
_LICENCE_FILE = re.compile(r'(?:un)?licen[cs]e|copying|copyright|notice|patents', re.I)
_PROSE = {'', '.txt', '.md', '.rst', '.gpl', '.apache', '.bsd', '.mit', '.html', '.lesser', '.lgpl'}


# ---- Reading licences ------------------------------------------------------------------------------------------------

def identify(text):
    """The identifiers of the licences whose words are in the text. An unknown text gives nothing."""
    words = re.sub(r'[^a-z0-9.]+', ' ', text.lower())
    found = set()
    later = 'any later version' in words.split('terms and conditions', 1)[0]
    if 'mozilla public license version 2.0' in words:
        found.add('MPL-2.0')                                    # Its text names the GNU licences too.
    elif 'gnu affero general public license version 3' in words:
        found.add('AGPL-3.0')
    elif 'gnu lesser general public license version 3' in words or 'lesser general public license' in words and later:
        found.add('LGPL-3.0-or-later' if later else 'LGPL-3.0-only')
    elif 'gnu lesser general public license version 2.1' in words:
        found.add('LGPL-2.1-or-later')
    elif 'gnu general public license version 3' in words or 'gnu general public license' in words and 'version 3 of the' in words:
        found.add('GPL-3.0-or-later' if later else 'GPL-3.0-only')
    elif 'gnu general public license version 2' in words:
        found.add('GPL-2.0-only')
    if 'business source license' in words:
        found.add('BUSL-1.1')
    if 'commons clause' in words:
        found.add('LicenseRef-Commons-Clause')
    if 'server side public license' in words:
        found.add('SSPL-1.0')
    if 'apache license version 2.0' in words:
        found.add('Apache-2.0')
    if 'permission is hereby granted free of charge to any person obtaining' in words:
        found.add('MIT' if 'shall be included in' in words else 'MIT-0')
    if re.search(r'permission to use copy modify and(?: or)? distribute this software for any purpose with or without fee is hereby granted',
                 words):
        found.add('ISC' if 'provided that the above copyright' in words else '0BSD')
    if 'redistribution and use in source and binary forms' in words:
        if 'all advertising materials' in words:
            found.add('BSD-4-Clause')
        found.add('BSD-3-Clause' if re.search(r'endorse or promote|used to endorse', words) else 'BSD-2-Clause')
    if 'this is free and unencumbered software released into the public domain' in words:
        found.add('Unlicense')
    if 'cc0 1.0 universal' in words:
        found.add('CC0-1.0')
    return found


def fits(expression, allowed):
    """Whether an SPDX expression is allowed: one side of an OR is enough, an AND needs both."""
    tokens = re.findall(r'\(|\)|[\w.+-]+(?: WITH [\w.-]+)?', expression)

    def one():
        token = tokens.pop(0)
        if token == '(':
            value = several('OR')
            if tokens.pop(0) != ')':
                raise ValueError
            return value
        if token in ('AND', 'OR', ')'):
            raise ValueError
        return token in allowed

    def several(word):
        """`AND` binds closer than `OR`."""
        part = one if word == 'AND' else lambda: several('AND')
        values = [part()]
        while tokens[:1] == [word]:
            tokens.pop(0)
            values.append(part())
        return any(values) if word == 'OR' else all(values)

    try:
        return several('OR') and not tokens
    except (IndexError, ValueError):
        return False


def check(parts, kind):
    wrong = [f'{part.name} {part.version}: {part.licence or "no known license"}' for part in parts
             if not part.licence or not fits(part.licence, ALLOWED[kind])]
    wrong += [f'{part.name} {part.version}: the text of the license is missing' for part in parts
              if not part.texts and 'Microsoft' not in part.licence]
    if wrong:
        raise LicenceError('These parts may not go into this package yet:\n  ' + '\n  '.join(sorted(wrong))
                           + '\nRead their licenses and see the head of packaging/notices.py.')


def _text(name):
    path = GPL if name == 'GPL-3.0' else TEXTS / f'{name}.txt'
    return path.read_text(encoding='utf-8')


def _read(path):
    return Path(path).read_text(encoding='utf-8', errors='replace').replace('\r\n', '\n')


def _is_text(name):
    path = Path(name)
    return bool(_LICENCE_FILE.match(path.name)) and path.suffix.lower() in _PROSE


def _system(name):
    """The known library behind a file name, '' for the interpreter, None for a stranger."""
    name = name.lower()
    for pattern, title in REFUSED.items():
        if re.match(pattern, name):
            raise LicenceError(f'{name} is {title}, which is under the GPL. The program does not need it. Leave it out with `excludes`.')
    return next((row for row in SYSTEM if re.match(row[0], name)), None)


def _known(title, version='', package=''):
    _, name, licence, source, text = next(row for row in SYSTEM if row[1] == title)
    return Part(name, version, licence, package or source, [_text(item) for item in (text or '').split()])


def _origin(path):
    """Version and exact source of a library that PyInstaller has taken from Debian or Ubuntu, else two empty texts."""
    def ask(*command):
        try:
            return subprocess.run(command, capture_output=True, text=True, timeout=30, check=True).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ''

    if not sys.platform.startswith('linux'):
        return '', ''
    # Since /lib is a link to /usr/lib, dpkg may know a file under the other name.
    names = {path, path.removeprefix('/usr'), '/usr' + path}
    package = next((found.partition(': ')[0].partition(',')[0] for name in sorted(names) if (found := ask('dpkg-query', '--search', name))), '')
    facts = ask('dpkg-query', '--show', '--showformat', '${source:Package} ${source:Version}', package).split() if package else []
    if len(facts) != 2:
        return '', ''
    system = 'ubuntu' if 'ubuntu' in ask('sh', '-c', '. /etc/os-release && echo "$ID"') else 'debian'
    place = f'https://launchpad.net/{system}/+source/{facts[0]}'
    return facts[1], f'{place}/{facts[1]}' if system == 'ubuntu' else place


# ---- Python ----------------------------------------------------------------------------------------------------------

def _real(path):
    return os.path.normcase(os.path.realpath(path))


def _distributions():
    """Every installed file -> its package."""
    from importlib import metadata
    owners = {}
    for found in metadata.distributions():
        for file in found.files or ():
            owners[_real(found.locate_file(file))] = found
    return owners


def _declared(meta):
    if value := meta.get('License-Expression'):
        return value
    classes = [line.rsplit(' :: ', 1)[-1] for line in meta.get_all('Classifier') or () if line.startswith('License ::')]
    names = {'MIT License': 'MIT', 'Mozilla Public License 2.0 (MPL 2.0)': 'MPL-2.0', 'ISC License (ISCL)': 'ISC',
             'Apache Software License': 'Apache-2.0', 'Python Software Foundation License': 'PSF-2.0'}
    if len(classes) == 1 and classes[0] in names:
        return names[classes[0]]
    value = (meta.get('License') or '').strip()
    return value if fits(value, FREE | SHARED) else ''


def _package(found):
    """One installed Python package with the texts that it brings, also those of the libraries copied into it."""
    meta = found.metadata
    name = re.sub(r'[-_.]+', '-', meta['Name']).lower()
    extra = PYTHON.get(name, {})
    files = [file for file in found.files or () if _is_text(file.name)]
    texts = [text for file in files if (path := Path(found.locate_file(file))).is_file() and (text := _read(path)).strip()]
    licence = extra.get('licence') or _declared(meta) or ' AND '.join(sorted(set().union(*map(identify, texts))))
    urls = dict(line.split(', ', 1) for line in meta.get_all('Project-URL') or () if ', ' in line)
    source = next((urls[key] for key in urls if re.search('source|repository|code|github', key, re.I)), '')
    note = [extra.get('note', '')]
    if extra.get('sbom'):
        note.append(_components(found))
    return Part(meta['Name'], meta['Version'], licence, source or meta.get('Home-page') or f"https://pypi.org/project/{meta['Name']}/",
                texts + [_text(file) for file in extra.get('files', ())], ' '.join(filter(None, note)))


def _components(found):
    """What the makers of a wheel say about the compiled part of it."""
    rows = []
    for file in found.files or ():
        if 'sboms' not in file.parts or file.suffix != '.json':
            continue
        for part in json.loads(_read(found.locate_file(file))).get('components', ()):
            licence = ' AND '.join(row.get('expression') or row['license'].get('id', '') for row in part.get('licenses', ()))
            if part['name'] == 'openssl' and not licence:
                licence = 'Apache-2.0'
            if not fits(licence, ALLOWED['desktop']):
                raise LicenceError(f"{found.metadata['Name']} contains {part['name']}: {licence or 'no known license'}")
            rows.append(f"{part['name']} {part.get('version', '')} ({licence})")
    return 'Compiled into it: ' + ', '.join(sorted(rows)) + '.' if rows else ''


def _interpreter():
    places = [Path(sysconfig.get_path('stdlib')) / 'LICENSE.txt', Path(sys.base_prefix) / 'LICENSE.txt']
    own = next((path for path in places if path.is_file()), None)
    return Part('Python', sys.version.split()[0], 'PSF-2.0', 'https://github.com/python/cpython',
                [_read(own) if own else _text('python'), _text('python-incorporated')],
                'The interpreter, its library and the software that both contain.')


def python_parts(entries, *, own=(ROOT,), strict=True):
    """Parts behind (name in the package, file, kind) of PyInstaller. A file that belongs to nobody stops the build."""
    owners = _distributions()
    own = [_real(path) for path in own]
    library = {_real(path) for path in (sysconfig.get_path('stdlib'), sysconfig.get_path('platstdlib'), sys.base_prefix)}
    packages, system, unknown = {}, {}, []

    def below(path, folders):
        return any(path == folder or path.startswith(folder + os.sep) for folder in folders)

    for name, source, *_ in entries:
        if not source or source == '-':
            continue
        path, base = _real(source), os.path.basename(os.path.realpath(source))
        extension = '.cpython-' in base or base.endswith(('.py', '.pyc', '.pyd', '.pyi')) or '.abi3.' in base
        native = not extension and re.search(r'\.(?:so|dylib|dll)(?:\.|$)|^Python$', base, re.I)
        # A module of OpenSSL is just called `legacy`. Its folder tells whose it is.
        module = os.path.basename(os.path.dirname(source)) == 'ossl-modules'
        library_part = _system('libcrypto' if module else base) if native else None
        if native and re.search(r'readline|gdbm', base, re.I) and not library_part:
            _system(base)
        found = owners.get(path)
        if found is not None:
            packages[found.metadata['Name']] = found
            if library_part and library_part[1]:                # A wheel may carry a library, as cffi does on Linux.
                system.setdefault(library_part[1], ('', ''))
        elif library_part is not None:
            if library_part[1]:
                system[library_part[1]] = _origin(path)
        elif base == 'base_library.zip' or not native and below(path, library) and not _INSTALLED.search(path):
            pass                                                # The library of Python itself.
        elif below(path, own) and not _INSTALLED.search(path):
            pass
        else:
            unknown.append(f'{name} <- {source}')
    if unknown and strict:
        raise LicenceError('Nobody owns these files of the package, so their license is unknown:\n  ' + '\n  '.join(sorted(unknown)))
    parts = [_interpreter(), *(_package(found) for found in packages.values())]
    for name in packages:
        for inside in PYTHON.get(re.sub(r'[-_.]+', '-', name).lower(), {}).get('inside', ()):
            system.setdefault(inside, ('', ''))
    parts += [_known(name, *system[name]) for name in sorted(system)]
    if unknown:
        parts.append(Part('Libraries of the system', '', 'MIT', '', ['\n'.join(sorted(unknown))], 'Not looked up in this trial build.'))
    return parts


# ---- Go --------------------------------------------------------------------------------------------------------------

def go_modules(program):
    """Module -> version, as the Go linker has written it into a finished program."""
    text = program.decode('latin-1')
    found, last = {}, None
    for kind, name, version in re.findall(r'(?:^|\n)(mod|dep|=>)\t([^\t\n]+)\t([^\t\n]*)', text):
        if kind == '=>':
            found.pop(last, None)
        found[name] = version
        last = name
    if not found:
        raise LicenceError('This program does not name its Go libraries')
    return found


def _module_folder(name, version, cache):
    escape = lambda value: re.sub('[A-Z]', lambda letter: '!' + letter[0].lower(), value)
    return Path(cache) / f'{escape(name)}@{escape(version)}'


def _go_source(name):
    if name.startswith(('github.com/', 'gitlab.com/', 'gitlab.torproject.org/')):
        path = re.sub(r'/v\d+$|\.git$', '', name)
        keep = path.split('/') if name.startswith('gitlab.torproject.org/') else path.split('/')[:3]
        return 'https://' + '/'.join(keep)
    return 'https://pkg.go.dev/' + name


def go_parts(modules, cache, *, version='', note='The run-time and the standard library.'):
    parts, missing = [], []
    for name, tag in sorted(modules.items()):
        folder = _module_folder(name, tag, cache)
        if not folder.is_dir():
            missing.append(f'{name}@{tag}')
            continue
        extra = GO.get(name, {})
        # Code that the author took over from somebody has its licence in a folder below.
        files = [path for path in sorted(folder.rglob('*'), key=lambda path: (len(path.parts), path)) if _is_text(path.name) and path.is_file()
                 and not any(part in _ASIDE or part.startswith('.') for part in path.relative_to(folder).parts[:-1])]
        texts = [_read(path) for path in files] + [_text(file) for file in extra.get('files', ())]
        licence = extra.get('licence') or ' AND '.join(sorted(set().union(*map(identify, texts))))
        parts.append(Part(name, tag, licence, _go_source(name), texts, extra.get('note', '')))
    if missing:
        raise LicenceError('Run `go mod download` first. These libraries are not on this computer:\n  ' + '\n  '.join(missing))
    root = Path(subprocess.run(['go', 'env', 'GOROOT'], check=True, capture_output=True, text=True).stdout.strip())
    parts.append(Part('Go', version, 'BSD-3-Clause', 'https://github.com/golang/go',
                      [_read(root / name) for name in ('LICENSE', 'PATENTS')], note))
    return parts


def _go_version(program):
    found = re.search(rb'go1\.\d+(?:\.\d+)?(?=[\x00-\x20\x80-\xff])', program)
    return found[0].decode()[2:] if found else ''


def _go_cache():
    return subprocess.run(['go', 'env', 'GOMODCACHE'], check=True, capture_output=True, text=True).stdout.strip()


# ---- The file --------------------------------------------------------------------------------------------------------

def render(title, lead, parts):
    """A table that a program can read, then every text once, with the names of the parts that it belongs to."""
    parts = sorted(parts, key=lambda part: part.name.casefold())
    texts = {}
    for part in parts:
        for text in part.texts:
            text = '\n'.join(line.rstrip() for line in text.replace('\f', '\n').strip('\n').splitlines())
            texts.setdefault(' '.join(text.split()), (text, []))[1].append(f'{part.name} {part.version}'.strip())
    lines = [title, '', lead, '', 'Name | Version | License | Source']
    lines += [' | '.join((part.name, part.version or '-', part.licence, part.source or '-')) for part in parts]
    if notes := [part for part in parts if part.note]:
        lines += ['', 'Remarks', *(f'\n{part.name}: {part.note}' for part in notes)]
    for number, (text, users) in enumerate(texts.values(), 1):
        lines += ['', f'==== {number} ==== ' + ', '.join(dict.fromkeys(users)), '', text]
    return '\n'.join(lines) + '\n'


def _lists(seeds=None, networks=None):
    """The packed lists of other people, as one part for each licence."""
    rows, parts = licences.lists(seeds, networks), []
    for licence in sorted({row['licence'] for row in rows}):
        texts = [licences.list_texts([row for row in rows if row['licence'] == licence])]
        if licence == 'GPL-3.0':            # GitHub's name for it. Only the phone packs such lists, see release/seeds.py.
            texts.append(_text(licence))
        parts.append(Part(f'Lists of servers and networks ({licence})', '', licence.replace('GPL-3.0', 'GPL-3.0-only'), licences.PROJECT, texts))
    return parts


def _core_text():
    """What is inside Mihomo, measured once for the pinned version, because its archives are pinned by SHA-256."""
    text = _read(TEXTS / 'mihomo.txt')
    version = json.loads((ROOT / 'proxy_workbench/vpn-cores.json').read_text('utf-8'))['version'].lstrip('v')
    if f'Mihomo {version}:' not in text.splitlines()[0]:
        raise LicenceError(f'licences/mihomo.txt is not about Mihomo {version}. Run packaging/notices.py core with its archives.')
    return text


def desktop(parts, system):
    parts = [*parts, *_lists()]
    check(parts, 'desktop')
    return render(f'Proxy Workbench {PRODUCT_VERSION} for {system}: the parts of other authors', (
        'Proxy Workbench itself is under the AGPL-3.0-only license. These parts are unchanged and keep their own licenses.\n'
        'The network component Mihomo is a separate program under the GPL-3.0. What it contains stands at the end.'), parts) \
        + '\n' + _core_text()


def frozen(analysis):
    """For a spec of PyInstaller: the `datas` entry with the notices of everything that it has collected."""
    from PyInstaller.config import CONF
    entries = [*analysis.scripts, *analysis.pure, *analysis.binaries, *analysis.datas]
    system = {'darwin': 'macOS', 'win32': 'Windows'}.get(sys.platform, 'Linux')
    parts = python_parts([*entries, *_loader()], own=(ROOT, CONF['workpath']))
    if system == 'Windows':
        parts.append(Part('Inno Setup', '', 'LicenseRef-Inno-Setup', 'https://github.com/jrsoftware/issrc', [_text('inno-setup')],
                          'It made the installer and the program that removes the app.'))
    path = Path(CONF['workpath']) / licences.NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(desktop(parts, system), encoding='utf-8', newline='\n')
    return [(f'proxy_workbench/{licences.NAME}', str(path), 'DATA')]


def _loader():
    """The start program that PyInstaller puts in front of ours. No list of collected files has it."""
    import PyInstaller
    return [('bootloader', str(Path(PyInstaller.__file__)), 'DATA')]


def _toc(value):
    """Every (name, file, kind) in the record that PyInstaller keeps of its analysis."""
    kinds = {'PYMODULE', 'PYMODULE-1', 'PYMODULE-2', 'PYSOURCE', 'PYSOURCE-1', 'PYSOURCE-2', 'EXTENSION', 'BINARY', 'DATA', 'EXECUTABLE'}
    if isinstance(value, tuple) and len(value) == 3 and value[2] in kinds:
        yield value
    elif isinstance(value, (tuple, list)):
        for item in value:
            yield from _toc(item)


def appimage(work, own, *, strict=True):
    """The notices of a Linux AppImage whose program was made in `work`."""
    record, = Path(work).rglob('Analysis-*.toc')
    entries = list(_toc(ast.literal_eval(record.read_text(encoding='utf-8'))))
    parts = python_parts([*entries, *_loader()], own=(*own, work), strict=strict)
    parts.append(Part('AppImage runtime', '', 'MIT AND LGPL-2.1-or-later AND BSD-2-Clause AND BSD-3-Clause AND Zlib',
                      'https://github.com/AppImage/type2-runtime',
                      [_text(name) for name in ('appimage-runtime', 'LGPL-2.1', 'squashfuse', 'musl', 'zstd', 'zlib')],
                      'It opens the image and contains libfuse (LGPL-2.1, https://github.com/libfuse/libfuse), squashfuse, musl, '
                      'Zstandard and zlib. It is unchanged. Its source and the scripts that build it with another libfuse are at the address above.'))
    return desktop(parts, 'Linux')


def android(binary, seeds, networks, tor=None):
    """The notices of the Android app: the libraries inside the engine and the packed lists."""
    program = Path(binary).read_bytes()
    modules = {name: tag for name, tag in go_modules(program).items() if not name.startswith('workbench.local/')}
    parts = [*go_parts(modules, _go_cache(), version=_go_version(program)), *_lists(seeds, networks)]
    if tor:
        text = _read(tor)
        version = re.match(r'tor (\d[\d.]*\d)', text)
        parts.append(Part('tor', version[1] if version else '', 'BSD-3-Clause AND GPL-3.0-only', 'https://gitlab.torproject.org/tpo/core/tor', [text]))
    check(parts, 'gpl')
    return render(f'Workbench VPN {PRODUCT_VERSION} for Android: the parts of other authors', (
        f'The app is under the GNU General Public License, version 3, as a whole. Its complete source code:\n{licences.PROJECT}'
        f'/tree/v{PRODUCT_VERSION}/native/android-vpn\nThe libraries inside it are unchanged and keep their own notices.'), parts)


def core(archives):
    """The libraries inside the pinned programs of Mihomo, over all systems whose archives are given."""
    pins = json.loads((ROOT / 'proxy_workbench/vpn-cores.json').read_text('utf-8'))
    modules, go = {}, set()
    for path in map(Path, archives):
        raw = path.read_bytes()
        if path.suffix == '.zip':
            with zipfile.ZipFile(path) as archive:
                raw = archive.read(next(name for name in archive.namelist() if name.endswith('.exe')))
        elif path.suffix == '.gz':
            raw = gzip.decompress(raw)
        for name, version in go_modules(raw).items():
            if name != 'github.com/metacubex/mihomo' and modules.setdefault(name, version) != version:
                raise LicenceError(f'{name} differs between the archives')
        go.add(_go_version(raw))
    parts = go_parts(modules, _go_cache(), version=', '.join(sorted(go)), note=(
        'The run-time and the standard library, with the changes that MetaCubeX makes for older systems: https://github.com/MetaCubeX/go'))
    check(parts, 'gpl')
    version = pins['version'].lstrip('v')
    return render(f'Mihomo {version}: the parts of other authors inside this program', (
        'Mihomo is a separate program under the GNU General Public License, version 3, by MetaCubeX and contributors.\n'
        f'Its source code: https://github.com/MetaCubeX/mihomo/tree/v{version}\n'
        'Its authors build it with .github/workflows/build.yml of that source. Before that they fill the empty file component/ca/ca-certificates.crt\n'
        'with the certificate authorities that Ubuntu trusts. That list comes from Mozilla and is under the MPL-2.0.'), parts)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0], allow_abbrev=False)
    modes = parser.add_subparsers(dest='mode', required=True)
    mode = modes.add_parser('python')
    mode.add_argument('--out', type=Path)
    mode = modes.add_parser('android')
    mode.add_argument('--binary', type=Path, required=True)
    mode.add_argument('--seeds', type=Path, default=ROOT / 'proxy_workbench/unblock/seed_servers.json')
    mode.add_argument('--tor', type=Path, help='the licences of the program tor, when it is packed')
    mode.add_argument('--out', type=Path, required=True)
    mode = modes.add_parser('core')
    mode.add_argument('archives', type=Path, nargs='+')
    mode.add_argument('--check', action='store_true', help='compare with licences/mihomo.txt instead of writing it')
    args = parser.parse_args(argv)
    try:
        if args.mode == 'python':
            pins = re.findall(r'^[\w-]+', (ROOT / 'requirements.txt').read_text('utf-8'), re.M)
            from importlib import metadata
            text = render('The libraries that requirements.txt names', '', [_package(metadata.distribution(name)) for name in pins])
            out = args.out
        elif args.mode == 'android':
            networks = ROOT / 'proxy_workbench/unblock/whitelist_data.json'
            text, out = android(args.binary, args.seeds, networks, args.tor), args.out
        else:
            text, out = core(args.archives), TEXTS / 'mihomo.txt'
            if args.check:
                if text != _read(out):
                    raise LicenceError('licences/mihomo.txt does not describe these archives')
                return print('licences/mihomo.txt is right')
    except (LicenceError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f'{exc}\n')
    if out is None:
        return print(text)
    out.write_text(text, encoding='utf-8', newline='\n')
    print(f'{out}: {len(licences.parts(text))} parts')


if __name__ == '__main__':
    main()
