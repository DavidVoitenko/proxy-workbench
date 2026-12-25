"""Put the source files into the folders of docs/architecture.md and follow every reference to them.

    python packaging/layout/move.py            # move, rewrite, stage the result; nothing is committed
    python packaging/layout/move.py --plan     # print "old -> new", change nothing
    python packaging/layout/move.py --check    # exit 1 when something is left to do
    python packaging/layout/move.py --layers   # imports that go against the order of the folders

The same tree always gives the same result, and a second run finds nothing to do. After the merge of an
older branch run it once more: new files go to their folders, former names in moved files are corrected.

``layout.json`` is the map. ``moved.json`` is written here: every former path with its present one.
``patch.py`` reads it to carry a patch over. ``# layout: keep`` at the end of a line protects that line.
"""
from __future__ import annotations

import argparse
import ast
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from fnmatch import fnmatch
from functools import partial
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import android  # noqa: E402
import generate  # noqa: E402
from names import PACKAGE, ROOTS, LayoutError, Names, dotted, load  # noqa: E402
from places import Places  # noqa: E402
import prepare  # noqa: E402
from rewrite import Rewriter  # noqa: E402

ROOT = HERE.parents[1]
OWN = HERE.relative_to(ROOT).as_posix() + '/'
MOVED = OWN + 'moved.json'
KNOWN = OWN + 'known_imports.json'

#: A file with this mark near its top moves, but its text stays.
KEEP_FILE = '# layout: keep file'
WORKERS = min(3, os.cpu_count() or 1)
BINARY = ('*.png', '*.jpg', '*.gif', '*.ico', '*.webp', '*.woff2', '*.zip', '*.gz', '*.jar', '*.mmdb', '*.icns', '*.pdf')
#: What was true for a release stays as it was.
HISTORY = ('CHANGELOG.md', 'docs/releases/*', 'docs/release-notes*', 'docs/checksums-*', 'tests/fixtures/source_samples/*')
#: People type these names or import them: a published name is not replaced here, because both work.
PUBLISHED = ('*.md', 'examples/*', 'integrations/*', 'compose*.yml', 'frontend/*', f'{PACKAGE}/ui/*')


def matches(name, patterns):
    return any(fnmatch(name, pattern) for pattern in patterns)


def tracked(root):
    raw = subprocess.run(['git', 'ls-files', '-z'], cwd=root, check=True, stdout=subprocess.PIPE).stdout.decode('utf-8')
    return {name for name in raw.split('\0') if name and (root / name).is_file() and not (root / name).is_symlink()}


class Tree:
    """The files of a checkout with the changes of this run on top."""

    def __init__(self, root):
        self.root = root
        self.files = tracked(root)
        self.changed = {}

    def read(self, name):
        if name in self.changed:
            return self.changed[name]
        try:
            return (self.root / name).read_bytes().decode('utf-8')
        except UnicodeDecodeError:
            return None


def published_names(tree, moved):
    """Former names in commands and imports of documents, examples, Compose files and messages of the program."""
    command = re.compile(rf'''-[mp][\\"',\s]+({PACKAGE}(?:\.[A-Za-z_]\w*)+)''')
    module = re.compile(rf'\b(?:from|import)\s+({PACKAGE}(?:\.[A-Za-z_]\w*)+)')
    items = re.compile(rf'\bfrom\s+({PACKAGE}(?:\.[A-Za-z_]\w*)*)\s+import\s+\(?([\w ,]+)')
    found = set()
    for name in tree.files | set(tree.changed):
        program = name.startswith(PACKAGE + '/') and name.endswith('.py')
        if not program and (not matches(name, PUBLISHED) or matches(name, BINARY)) or name.startswith(OWN):
            continue
        text = tree.read(name) or ''
        if program:
            found.update(re.findall(rf'-m ({PACKAGE}(?:\.[A-Za-z_]\w*)+)', text))
            continue
        found.update(command.findall(text))
        found.update(module.findall(text))
        for start, names in items.findall(text):
            found.update(f'{start}.{word.split()[0]}' for word in names.split(',') if word.split())
    result = set()
    for full in found:
        parts = full.split('.')
        for size in range(len(parts), 1, -1):
            if '.'.join(parts[:size]) in moved:
                result.add('.'.join(parts[:size]))
                break
    return result


def begin(names, channels):
    global rewriter
    rewriter = Rewriter(names, channels)


def rewritten(job):
    """The new text of one file, an error, and what a person should look at."""
    name, target, text = job
    rewriter.left = []
    published = matches(name, PUBLISHED)
    try:
        if name.endswith(('.py', '.spec')):
            return rewriter.python(text, path=name, target=target, published=published), None, rewriter.left
        return rewriter.text(text, path=name, published=published), None, rewriter.left
    except (SyntaxError, LayoutError) as error:
        return None, str(error), []


def compute(root, jdk=None, library=None):
    """Everything the run would do: moves, and the new content of each changed file."""
    tree = Tree(root)
    earlier = load(root / MOVED)
    places = Places(root / OWN / 'layout.json')
    if not earlier:
        tree.changed.update(prepare.prepare(tree.read, tree.files))
    fresh = set(tree.changed) - tree.files
    files = tree.files | fresh
    moves, missing = places.package(files, earlier)
    test_moves, unplaced = places.tests(files, moves, tree.read)
    classes, homeless = android.plan(places.data['android'], files, tree.read)
    if missing or unplaced or homeless:
        raise LayoutError('\n'.join([*missing, *unplaced, *homeless]))
    moves.update(test_moves)
    moves.update({old: new for old, (new, _) in classes.items() if new != old})
    names = Names(files, moves, earlier)
    if classes and any(new != old for old, (new, _) in classes.items()):
        present = {new: old for old, new in moves.items()}
        everything = android.packages(files, tree.read) | {old: package for old, (_, package) in classes.items()}
        for new, text in android.rewrite(tree, classes, everything, jdk, library).items():
            old = present.get(new, new)
            if text != tree.read(old):
                tree.changed[old] = text
        names.classes = {f'{android.NAME}.{Path(old).stem}': f'{package}.{Path(old).stem}' for old, (_, package) in classes.items()}
        build = f'{android.APP}/build.sh'
        if 'src/*.java' in tree.read(build):
            tree.changed[build] = android.scripts(classes, tree.read(build))
    names.public = published_names(tree, names.moved)
    # What 3.3.3 told people to start, beside what the present documents tell.
    names.public |= {f'{PACKAGE}.{name}' for name in places.data['package']['published'] if f'{PACKAGE}.{name}' in names.moved}
    if earlier:
        names.public |= former_table(tree)
    channels = [dotted(name) for name in files if name.startswith(PACKAGE + '/') and name.endswith('.py')
                and 'getLogger(__name__)' in tree.read(name)]
    contents, wrong, left = {}, [], []
    anchored = {f'{PACKAGE}/{name}.py' for name in places.data['package']['anchors']} if earlier else set()
    interesting = re.compile('|'.join(map(re.escape, sorted(names.starts | set(ROOTS)))))
    work = []
    for name in sorted(files):
        if name.startswith(OWN) or name in anchored or matches(name, BINARY) or matches(name, HISTORY):
            continue
        text = tree.read(name)
        target = moves.get(name, name)
        if text is None or KEEP_FILE in text[:300] or not name.endswith('.py') and not interesting.search(text):
            if name in tree.changed:
                contents[target] = text
            continue
        work.append((name, target, text))
    with ProcessPoolExecutor(WORKERS, initializer=begin, initargs=(names, channels)) as pool:
        for (name, target, text), (result, error, notes) in zip(work, pool.map(rewritten, work, chunksize=40)):
            left += notes
            if error:
                wrong.append(f'{name}: {error}')
            elif result != text or name in tree.changed:
                contents[target] = result
    if wrong:
        raise LayoutError('\n'.join(wrong))

    after = (files - moves.keys()) | set(moves.values())

    def current(name):
        if name in contents:
            return contents[name]
        old = next((old for old, new in moves.items() if new == name), name)
        return tree.read(old)

    extra = generate.inits(places, after)
    after |= extra.keys()
    extra.update(generate.anchors(places, names, current))
    extra[f'{PACKAGE}/_moved.py'] = generate.table(names)
    after |= extra.keys()
    extra['pyproject.toml'] = generate.package_list(after, current('pyproject.toml'))
    extra['.dockerignore'] = generate.docker_list(after, current('.dockerignore'))
    for language, name in (('en', 'docs/architecture.md'), ('ru', 'docs/architecture.ru.md')):
        table = generate.folder_table(places, after, current(name), language)
        table = table.replace(
            '<!-- folders: written by packaging/layout/move.py -->\n|',
            '<!-- folders: written by packaging/layout/move.py -->\n\n|',
            1,
        )
        extra[name] = table.replace(
            '|\n<!-- end of folders -->',
            '|\n\n<!-- end of folders -->',
            1,
        )
    extra[MOVED] = json.dumps(dict(sorted(names.moved_files.items())), indent=0) + '\n'
    for name, text in extra.items():
        path = root / name
        if name not in moves and path.is_file() and path.read_text(encoding='utf-8') == text:
            contents.pop(name, None)
        else:
            contents[name] = text
    return names, contents, left + generate.hidden(places, names), places, after


def former_table(tree):
    """The published names of the first run stay published."""
    text = tree.read(f'{PACKAGE}/_moved.py') or 'MOVED = {}'
    for node in ast.parse(text).body:
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            return {f'{PACKAGE}.{name}' for name in ast.literal_eval(node.value)}
    return set()


def apply(root, moves, contents):
    """Rename and write, then stage exactly these paths. A failure on the way puts every file back."""
    undo = []
    try:
        for name in sorted({*contents, *moves.values()}):
            for folder in reversed(Path(name).parents):
                if not (root / folder).is_dir():
                    undo.append((folder, partial(os.rmdir, root / folder)))
                    (root / folder).mkdir()
        for old, new in moves.items():
            if (root / old).is_file():
                undo.append((old, partial(os.rename, root / new, root / old)))
                os.rename(root / old, root / new)
        for name, text in contents.items():
            path = root / name
            undo.append((name, partial(path.write_bytes, path.read_bytes()) if path.is_file() else partial(os.unlink, path)))
            path.write_bytes(text.encode('utf-8'))
        paths = '\0'.join(dict.fromkeys([*moves, *moves.values(), *contents])).encode('utf-8')
        subprocess.run(['git', 'update-index', '--add', '--remove', '-z', '--stdin'], cwd=root, check=True, input=paths,
                       stderr=subprocess.PIPE)
    except BaseException as error:
        for name, action in reversed(undo):
            try:
                action()
            except FileNotFoundError:
                pass  # this step had not happened yet
            except OSError as problem:
                print(f'not restored: {name}: {problem}', file=sys.stderr)
        if isinstance(error, (OSError, subprocess.CalledProcessError)):
            reason = (getattr(error, 'stderr', None) or b'').decode(errors='replace').strip() or error
            raise LayoutError(f'nothing was moved: {reason}') from error
        raise


def leftovers(root):
    """Bytecode of the old places. Python would not use it, people would find it."""
    for top in (PACKAGE, 'tests', 'packaging', 'native', 'frontend'):
        for folder in list((root / top).rglob('__pycache__')):
            shutil.rmtree(folder, ignore_errors=True)


# the order of the folders -------------------------------------------------

def against(root, places):
    """Imports that a module does on load from a folder that stands above its own: 'module > module'."""
    level = {folder: number for number, row in enumerate(places.data['package']['layers']) for folder in row}
    package = root / PACKAGE
    found = defaultdict(list)
    for path in sorted(package.rglob('*.py')):
        parts = path.relative_to(package).with_suffix('').parts
        if len(parts) < 2 or parts[0] not in level:
            continue
        for node in on_load(ast.parse(path.read_text(encoding='utf-8'))):
            module = node.module.split('.') if node.module else []
            if node.level:
                base = [*parts[:len(parts) - node.level], *module]
            elif module[0] == PACKAGE:
                base = module[1:]
            else:
                continue
            for item in node.names:
                target = [*base, item.name]
                if not (package.joinpath(*target).with_suffix('.py')).is_file():
                    target = base
                if target and level.get(target[0], 0) > level[parts[0]]:
                    found['.'.join(parts)].append('.'.join(target))
    return sorted({f'{module} > {target}' for module, targets in found.items() for target in targets})


def on_load(tree):
    pending = [tree]
    while pending:
        for child in ast.iter_child_nodes(pending.pop()):
            if isinstance(child, ast.ImportFrom):
                yield child
            elif not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                pending.append(child)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0], allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='change nothing, exit 1 when something is left to do')
    mode.add_argument('--plan', action='store_true', help='print the moves')
    mode.add_argument('--layers', action='store_true', help='print imports that go against the order of the folders')
    parser.add_argument('--jdk', default=os.environ.get('JAVA_HOME'), help='folder of a JDK, 17 or newer; JAVA_HOME by default')
    parser.add_argument('--android-jar', default=os.environ.get('ANDROID_JAR'),
                        help='android.jar of API 35, as native/android-vpn/build.sh fetches it; ANDROID_JAR by default')
    parser.add_argument('--root', type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if sys.version_info < (3, 12):
        parser.error('needs Python 3.12 or newer to read f-strings')
    root = args.root.resolve()
    try:
        if args.layers:
            print('\n'.join(against(root, Places(root / OWN / 'layout.json'))))
            return 0
        names, contents, left, places, after = compute(root, args.jdk, args.android_jar)
        if args.plan:
            print('\n'.join(f'{old} -> {new}' for old, new in names.moves.items()))
            return 0
        if args.check:
            for old, new in names.moves.items():
                print(f'to move: {old} -> {new}')
            for name in sorted(contents):
                print(f'to write: {name}')
            return 1 if names.moves or contents else 0
        dirty = subprocess.run(['git', 'status', '--porcelain', '--untracked-files=no'], cwd=root, check=True,
                               capture_output=True, text=True).stdout
        if dirty:
            raise LayoutError(f'commit or undo these changes first:\n{dirty}')
        apply(root, names.moves, contents)
        leftovers(root)
        if names.first:
            known = json.dumps(against(root, places), indent=0) + '\n'
            (root / KNOWN).write_text(known, encoding='utf-8')
            subprocess.run(['git', 'add', '--', KNOWN], cwd=root, check=True)
        for item in [*left, *places.sizes(after)]:
            print(f'look at: {item}', file=sys.stderr)
        print(f'moved {len(names.moves)}, wrote {len(contents)}, {len(names.public)} former names stay importable')
        return 0
    except LayoutError as error:
        print(f'error: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
