"""The Android sources: one flat package becomes several. ``Packages.java`` does the Java part.

The classes that the manifest names stay in the first package under their old names. Android remembers them on
every phone: the icon of the home screen, the button of the quick settings, the VPN that is always on.
"""
from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile

from names import LayoutError
from places import UNKNOWN

APP = 'native/android-vpn'
NAME = 'org.proxyworkbench.vpn'
HERE = Path(__file__).resolve().parent


def loose(files):
    """Classes in the flat folders, and the tests of the JVM."""
    sources = sorted(path for path in files if re.fullmatch(rf'{APP}/src/\w+\.java', path))
    tests = sorted(path for path in files if re.fullmatch(rf'{APP}/tests/(?:\w+Test|Texts)\.java', path))
    return sources, tests


def place(data, name):
    for package, entry in data['packages'].items():
        if name in entry['classes']:
            return package
    for rule in data['rules']:
        if re.fullmatch(rule['match'], name):
            return rule['package']
    return None


def plan(data, files, read):
    """old path -> (new path, Java package)"""
    sources, tests = loose(files)
    result, missing = {}, []
    for path in sources:
        name = PurePosixPath(path).stem
        package = place(data, name)
        if package is None:
            missing.append(UNKNOWN.format(path=path, key=name, root=APP + '/src'))
            continue
        folder = package.replace('.', '/')
        result[path] = f'{APP}/src/{folder}/{name}.java'.replace('//', '/'), '.'.join(filter(None, (NAME, package)))
    known = {PurePosixPath(path).stem for path in files if path.startswith(f'{APP}/src/')}
    for path in tests:
        name = PurePosixPath(path).stem
        subject = data['tests'].get(name) or name.removesuffix('Test')
        package = place(data, subject) if subject in known else data['tests'].get(name)
        if package is None:
            missing.append(f'{path}: no class {subject} for it. Add "{name}": "<class or package>" to android.tests in layout.json')
            continue
        folder = package.replace('.', '/')
        result[path] = f'{APP}/tests/unit/{folder}/{name}.java'.replace('//', '/'), '.'.join(filter(None, (NAME, package)))
    texts = read(f'{APP}/AndroidManifest.xml') or ''
    for name in re.findall(r'android:name="\.(\w+)"', texts):
        if result.get(f'{APP}/src/{name}.java', (None, NAME))[1] != NAME:
            missing.append(f'{name} is a component of the manifest and keeps its name: put it into the first package')
    return result, missing


def flat(text):
    """A class that has its package already, as it would look in the flat one: so a merged branch is read as a whole."""
    text = re.sub(rf'(?m)^package {re.escape(NAME)}(?:\.\w+)*;', f'package {NAME};', text)
    return re.sub(rf'"(?:\\.|[^"\\\n])*"|(?<![\w.]){re.escape(NAME)}\.(?:[a-z]\w*\.)+(?=[A-Z])',
                  lambda match: match[0] if match[0][0] == '"' else NAME + '.', text)


def packages(files, read):
    """Every class of the application, of its tests and of a harness beside them, with the package it has now."""
    result = {}
    for path in files:
        if re.match(rf'{APP}/(?:src|tests)/.*\.java$', path):
            package = re.search(rf'(?m)^package ({re.escape(NAME)}(?:\.\w+)*);', read(path))
            if package and (guest(path) is False or package[1] == NAME):
                result[path] = package[1]
    return result


def guest(path):
    """A harness needs libraries that are not here. What the compiler cannot read in it is no error."""
    return not re.match(rf'{APP}/(?:src/|tests/unit/|tests/\w+\.java)', path)


def scripts(rows, text):
    """build.sh finds the classes in folders and starts the tests by their new names."""
    names = {PurePosixPath(old).stem: package.removeprefix(NAME).lstrip('.') for old, (_, package) in rows.items() if '/tests/' in old}

    def listed(match):
        return match[1] + ' '.join('.'.join(filter(None, (names.get(name, ''), name))) for name in match[2].split()) + match[3]
    edits = ((r'for file in src/\*\.java; do', "for file in $(find src -name '*.java' | sort); do"),
             (r'tests/Texts\.java tests/\*Test\.java', "$(find tests/unit -name '*.java')"),
             (r'(-d "\$out/classes") src/\*\.java', r"\1 $(find src -name '*.java')"))
    for old, new in edits:
        text, count = re.subn(old, new, text)
        if count != 1:
            raise LayoutError(f'{APP}/build.sh: expected once, found {count} times: {old}')
    return re.sub(r'(for name in )(\w+Test(?: \w+Test)*)(; do)', listed, text)


def rewrite(tree, rows, everything, jdk, library):
    """The new texts of the classes: new path -> text."""
    java = Path(jdk) / 'bin/java' if jdk else 'java'
    if not library or not Path(library).is_file():
        raise LayoutError('the Android sources need --android-jar (android.jar of API 35, build.sh fetches it) and --jdk (17 or newer)')
    with tempfile.TemporaryDirectory(prefix='layout-') as work:
        work = Path(work).resolve()
        lines = []
        for old in sorted(everything):
            new, package = rows.get(old) or (old, everything[old])
            source = work / 'old' / old
            source.parent.mkdir(parents=True, exist_ok=True)
            source.write_text(flat(tree.read(old)), encoding='utf-8')
            lines.append(f"{old}\t{new}\t{package}\t{'guest' if guest(old) else 'own'}\n")
        (work / 'list').write_text(''.join(lines), encoding='utf-8')
        done = subprocess.run([str(java), str(HERE / 'Packages.java'), work / 'old', NAME, library, work / 'list', work / 'new'],
                              capture_output=True, text=True, env=dict(os.environ, LC_ALL='C'))
        if done.returncode:
            raise LayoutError(f'Packages.java: {done.stderr.strip()[-3000:]}')
        print(done.stdout.strip())
        return {path.relative_to(work / 'new').as_posix(): path.read_text(encoding='utf-8')
                for path in sorted((work / 'new').rglob('*.java'))}
