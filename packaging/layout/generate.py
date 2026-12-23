"""Files that follow from the map: folders of the package, launchers, lists of builds, the table in the documents."""
from __future__ import annotations

import ast
import re

from names import PACKAGE, LayoutError

#: Folders with data of the package. They are not modules.
RESOURCES = ('data', 'demo', 'gallery', 'ui', 'tray')
TEXT = {'en': ('Folder', 'What is in it'), 'ru': ('Папка', 'Что в ней')}


def table(names):
    rows = ''
    for old in sorted(names.public):
        new = names.moved[old]
        if old in names.after:
            continue  # a folder has this name now, see hidden()
        # Paths, not dotted names: "vpn.ssh.host" would read as a network destination.
        rows += f"    {old.removeprefix(PACKAGE + '.')!r}: {new.removeprefix(PACKAGE + '.').replace('.', '/')!r},\n"
    return ('"""Module names that people type or import, and where the code is now. '
            'Written by packaging/layout/move.py."""\n\n'
            f'MOVED: dict[str, str] = {{\n{rows}}}\n')


def hidden(places, names):
    """Published names that a new folder took. A launcher covers the command, an import needs a new line in the text."""
    anchors = {f'{PACKAGE}.{name}' for name, anchor in places.data['package']['anchors'].items() if anchor['kind'] == 'script'}
    anchors |= {f'{PACKAGE}.{name}' for name in places.data['package']['names']}
    return [f'{old} is a folder now, people know it as a module: its code is in {names.moved[old]}'
            for old in sorted(names.public) if old in names.after and old not in anchors]


def folders(paths, root):
    found = set()
    for path in paths:
        if path.startswith(root + '/') and path.endswith('.py') and not path.startswith('tests/fixtures/'):
            parts = path.split('/')[:-1]
            found.update('/'.join(parts[:size]) for size in range(1, len(parts) + 1))
    return sorted(found)


def shared(places, folder):
    """A folder that took the name of a module still gives the few names that people import from it."""
    entry = places.data['package']['names'].get(folder)
    if not entry:
        return ''
    module, names = entry['module'].rpartition('/')[2], entry['names']
    return f'''

def __getattr__(name):
    if name in {tuple(names)!r}:  # a published import, see {entry['why']}
        from . import {module}
        return getattr({module}, name)
    raise AttributeError(f'module {{__name__!r}} has no attribute {{name!r}}')
'''


def inits(places, after):
    """``__init__.py`` with one line of text: an installed release refuses an empty file."""
    result = {}
    for folder in folders(after, PACKAGE):
        name = f'{folder}/__init__.py'
        if name not in after:
            entry = places.folders.get(folder.removeprefix(PACKAGE + '/'))
            about = entry['en'] if entry else folder.rpartition('/')[2].capitalize()
            result[name] = f'"""{about}."""\n' + shared(places, folder.removeprefix(PACKAGE + '/'))
    for folder in folders(after, 'tests'):
        name = f'{folder}/__init__.py'
        if name not in after:
            about = folder.removeprefix('tests').strip('/')
            text = f'Tests of proxy_workbench/{about}.' if about in places.folders else {
                '': 'The tests of the project. docs/architecture.md says where a new one goes.',
                'support': 'What tests share: local servers, sample data, the guard against the network.',
                'project': 'Tests of the repository itself: builds, workflows, documents.',
                'android': 'Tests of the Android application that need no phone.',
                'native': 'Tests of the native helpers.'}.get(about, f'Tests: {about}.')
            result[name] = f'"""{text}"""\n'
    return result


def constant(text, name):
    values = [ast.literal_eval(node.value) for node in ast.parse(text).body
              if isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == name]
    if len(values) != 1:
        raise LayoutError(f'{name} is no longer one literal in its module')
    return values[0]


def anchors(places, names, read):
    """Files that released versions open by path. See ``anchors`` in layout.json."""
    result = {}
    for name, anchor in places.data['package']['anchors'].items():
        module = f"{PACKAGE}/{anchor['module']}.py"
        if names.moved_files.get(f'{PACKAGE}/{name}.py') != module:
            continue
        text = f'"""{anchor["why"]}\n\nThe code lives in {anchor["module"]}.py.\n"""\n'
        if anchor['kind'] == 'script':
            text += f'''from pathlib import Path
import sys

if __name__ == '__main__':
    # A login item runs this file from an arbitrary folder. Without the folder of the
    # script on the path no module of ours can stand in for one of the standard library.
    folder = Path(__file__).resolve().parent
    if sys.path and Path(sys.path[0]).resolve() == folder:
        sys.path.pop(0)
    sys.path.insert(0, str(folder.parent))
    from {PACKAGE}.{anchor['entry']} import main
    raise SystemExit(main())
'''
            command, _, entry = anchor['entry'].rpartition('.')
            result[f'{PACKAGE}/{name}/__main__.py'] = (
                f'"""``python -m {PACKAGE}.{name}`` is what login items of macOS start."""\n'
                f'from .{entry} import main\n\nif __name__ == \'__main__\':\n    raise SystemExit(main())\n')
        elif anchor['kind'] == 'constants':
            for key, place in anchor['names'].items():
                text += f"{key} = {constant(read(f'{PACKAGE}/{place}.py'), key)!r}\n"
        result[f'{PACKAGE}/{name}.py'] = text
    return result


def package_list(after, text):
    """The explicit setuptools list. Data folders keep their own entries."""
    match = re.search(r'(?m)^packages = \[[^\]]*\]$', text)
    if not match:
        raise LayoutError('pyproject.toml has no list of packages on lines of its own')
    listed = ast.literal_eval(match[0].partition('=')[2].strip())
    extra = [item for item in listed if item.split('.')[1:2] and item.split('.')[1] in RESOURCES]
    rows = ''.join(f'  "{item}",\n' for item in (*(folder.replace('/', '.') for folder in folders(after, PACKAGE)), *extra))
    return text[:match.start()] + f'packages = [\n{rows}]' + text[match.end():]


def docker_list(after, text):
    start, end = '# Package folders, listed by packaging/layout/move.py.\n', '# End of package folders.\n'
    if start not in text:
        raise LayoutError('.dockerignore has no place for the package folders')
    rows = ''.join(f'!{folder}/\n{folder}/**\n!{folder}/*.py\n' for folder in folders(after, PACKAGE)[1:])
    head, rest = text.split(start)
    return head + start + rows + end + rest.split(end)[1]


def folder_table(places, after, text, language):
    """The table between the two marks of docs/architecture*.md."""
    start, end = '<!-- folders: written by packaging/layout/move.py -->\n', '<!-- end of folders -->\n'
    if start not in text:
        raise LayoutError('docs/architecture.md has no place for the table of folders')
    present = set(folders(after, PACKAGE))
    rows = f'| {TEXT[language][0]} | {TEXT[language][1]} |\n| --- | --- |\n'
    for folder, entry in places.folders.items():
        if f'{PACKAGE}/{folder}' in present:
            rows += f'| `{folder}/` | {entry[language]} |\n'
    head, rest = text.split(start)
    return head + start + rows + end + rest.split(end)[1]
