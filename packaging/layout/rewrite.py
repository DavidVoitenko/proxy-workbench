"""Follow moved files in every text that names them.

Python is read with ``ast`` and ``tokenize`` and edited at exact positions, the rest of a file keeps its
bytes. ``# layout: keep`` at the end of a line protects the strings and the comment on that line.
"""
from __future__ import annotations

import ast
from bisect import bisect
from collections import Counter, defaultdict
import io
from pathlib import PurePosixPath
import re
import token
import tokenize

from names import PACKAGE, ROOTS, LayoutError, dotted

KEEP = '# layout: keep'
WIDTH = 118
LOGGERS = {'getLogger', 'assertLogs', 'assertNoLogs'}
_NAME = r'[A-Za-z_]\w*'
_ROOT = '|'.join(ROOTS)
_ITEM = rf'{_NAME}(?: as {_NAME})?'
#: One pass finds imports inside other programs, paths and dotted names, so nothing is rewritten twice.
MENTION = re.compile(
    rf'(?P<statement>(?:\b|(?<=\\n))from (?:{_ROOT})(?:\.{_NAME})* import (?:\(\s*{_ITEM}(?:,\s*{_ITEM})*,?\s*\)|{_ITEM}(?:, ?{_ITEM})*))'
    rf'|(?P<path>(?<![\w-])(?:[\w.@{{}}$-]+/)+[\w.-]+\.[A-Za-z]\w*)'
    rf'|(?P<dotted>(?<![\w./-])(?:{_ROOT})(?:\.{_NAME})+)'
    r'|(?P<java>(?<![\w.])org\.proxyworkbench\.vpn\.[A-Z]\w*)')
BARE = re.compile(rf'(?<![\w./*-])({_NAME}\.py)\b')
PINNED = re.compile(r'/(?:blob|raw|tree)/([^/\s]+)/')
RAW = re.compile(r'raw\.githubusercontent\.com/')


class Source:
    """Text with AST positions converted to offsets."""

    def __init__(self, text):
        self.text = text
        self.lines = text.split('\n')
        self.starts = [0]
        for line in self.lines:
            self.starts.append(self.starts[-1] + len(line) + 1)
        self.edits = {}

    def offset(self, line, column):
        raw = self.lines[line - 1]
        if not raw.isascii():
            column = len(raw.encode('utf-8')[:column].decode('utf-8'))
        return self.starts[line - 1] + column

    def span(self, node):
        return self.offset(node.lineno, node.col_offset), self.offset(node.end_lineno, node.end_col_offset)

    def kept(self, first, last=None):
        return any(KEEP in self.lines[number - 1] for number in {first, last or first})

    def replace(self, start, end, new):
        if self.text[start:end] != new:
            self.edits[start, end] = new

    def result(self):
        text, last = [], 0
        for (start, end), new in sorted(self.edits.items()):
            if start < last:
                raise LayoutError(f'overlapping edits near {self.text[start:end][:60]!r}')
            text += [self.text[last:start], new]
            last = end
        return ''.join(text) + self.text[last:]


class Rewriter:
    """The texts of one run. ``left`` collects what a person has to look at."""

    def __init__(self, names, channels=()):
        self.names = names
        self.channels = set(channels)  # modules whose log channel is their own name
        self.left = []

    def python(self, text, *, path=None, target=None, published=False):
        """One Python source. ``path`` and ``target`` are its place before and after."""
        source = Source(text)
        _Python(self, source, ast.parse(text), path, target or path, published).run()
        return source.result()

    def text(self, text, *, path='', published=False):
        """Documentation, workflows, shell. ``published`` keeps the module names that people type."""
        def bare(match):
            return self.names.bare.get(match[1], match[1])
        result = MENTION.sub(lambda match: self.mention(match, text, folder=path.rpartition('/')[0],
                                                        published=published, java=path.endswith('.java')), text)
        return BARE.sub(bare, result) if path.endswith('.md') else result

    def prose(self, text):
        """A comment or a docstring."""
        result = MENTION.sub(lambda match: self.mention(match, text, published=True), text)
        return BARE.sub(lambda match: self.names.bare.get(match[1], match[1]), result)

    def mention(self, match, text, *, folder='', published=False, java=False, command=False):
        found = match[0]
        before = text[max(0, match.start() - 200):match.start()]
        if match['java']:  # Packages.java did the code of Java, its texts in quotes are examples
            return found if java else self.names.classes.get(found, found)
        if match['path']:
            pinned = PINNED.search(before[-80:] + found)
            if pinned and pinned[1] not in ('main', 'HEAD', 'master'):
                return found  # a link to a release keeps the path of that release
            new = self.names.suffix(found)
            if new is None and folder and not re.search(r'://\S*$', before):
                new = self.beside(found, folder)
            return new or found
        if match['statement']:
            names = re.findall(rf'({_NAME})(?: as {_NAME})?', re.split(r'\bimport\b', found, maxsplit=1)[1])
            module = found.split()[1]
            if published and (self.names.published(module) or any(self.names.published(f'{module}.{name}') for name in names)):
                return found
            try:
                source = Source(found)
                _Python(self, source, ast.parse(found), None, None, False, inline=True).run()
                return source.result()
            except SyntaxError:
                return found
        # A command keeps the name that people type: "-m proxy_workbench.x", and in a test the rest of such a line.
        command = command or re.search(r'-[mp][\'",]*\s+[\'"]?$', before) or (
            found in self.names.public and re.match(r' (?:["$-]|[a-z-]+\b)', text[match.end():match.end() + 9]) and not published)
        if command and self.names.published(found):
            return found
        if published and re.search(r'(?:\b|\\n)(?:from|import)\s+$', before) and self.names.published(found):
            return found
        new = self.names.resolve(found.split('.'))
        return '.'.join(new) if new else found

    def beside(self, found, folder):
        """A path that is relative to the file that names it."""
        parts = [part for part in folder.split('/') if part]
        for part in found.split('/'):
            if part == '..':
                if not parts:
                    return None
                parts.pop()
            elif part != '.':
                parts.append(part)
        old = '/'.join(parts)
        new = self.names.file(old)
        if new is None:
            return None
        # Keep the part of the spelling that leads to the common folder.
        tail = found
        while not old.endswith(tail):
            tail = tail.partition('/')[2]
        lead, common = found[:len(found) - len(tail)], old[:len(old) - len(tail)]
        return lead + new[len(common):] if new.startswith(common) else None


class _Python:
    """One Python file being rewritten."""

    def __init__(self, rewriter, source, tree, path, target, published, inline=False):
        self.r, self.s, self.tree = rewriter, source, tree
        self.names = rewriter.names
        self.path, self.target = path, target
        self.published, self.inline = published, inline
        self.parents, self.nodes = {}, [tree]
        for node in self.nodes:  # grows while it runs: every node, parents first
            for child in ast.iter_child_nodes(node):
                self.parents[child] = node
                self.nodes.append(child)
        self.package = self.package_of(path)
        self.new_package = self.package_of(target)
        former = self.names.was.get(dotted(path)) if path else None
        self.former_package = former.split('.')[:-1] if former else None
        self.docstrings = set()
        for node in self.nodes:
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
                first = node.body[0]
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                    self.docstrings.add((first.value.lineno, first.value.col_offset))
        self.assigned = defaultdict(list)
        self.uses = Counter()
        for node in self.nodes:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                self.assigned[node.targets[0].id].append(node.value)
            elif isinstance(node, ast.Name):
                self.uses[node.id] += 1
        self.modules = self.bindings()

    @staticmethod
    def package_of(path):
        return dotted(path).split('.')[:-1] if path and path.split('/')[0] in ROOTS else None

    def label(self, node):
        return f'{self.target or self.path or "text"}:{node.lineno}'

    def run(self):
        for node in self.nodes:
            if isinstance(node, ast.ImportFrom):
                self.import_from(node)
            elif isinstance(node, ast.Import):
                self.import_plain(node)
            elif isinstance(node, ast.Attribute):
                self.chain(node)
            elif isinstance(node, ast.Call):
                self.channel(node)
                self.dynamic(node)
                self.listing(node)
            elif isinstance(node, (ast.For, ast.GeneratorExp, ast.ListComp, ast.SetComp, ast.DictComp)):
                self.name_list(node)
        # Paths last: they look at whole expressions and skip what is done.
        for node in self.nodes:
            if isinstance(node, (ast.BinOp, ast.Call, ast.Attribute, ast.Subscript)):
                self.location(node)
        self.tokens()

    # imports --------------------------------------------------------------

    def base(self, node, name=None):
        """Full dotted parts of the module after ``from``, in the names of the present tree or of the former one."""
        module = node.module.split('.') if node.module else []
        if not node.level:
            if module[0] in ROOTS:
                return module
            if self.path and self.path.startswith('tests/') and f'tests.{module[0]}' in self.names.moved:
                return ['tests', *module]  # discovery used to put tests/ itself on the path
            return None
        for package in (self.package, self.former_package):
            if package is None or node.level - 1 >= len(package):
                continue
            base = [*package[:len(package) - node.level + 1], *module]
            wanted = [base] if module else [[*base, name or item.name] for item in node.names]
            if package is self.package and self.names.first or any(self.former_or_now(item) for item in wanted):
                return base
        return [*self.package[:len(self.package) - node.level + 1], *module] if self.package else None

    def former_or_now(self, parts):
        name = '.'.join(parts)
        return name in self.names.before or name in self.names.moved

    def bindings(self):
        """Local names bound to modules, by their dotted name in this text."""
        found = {}
        for node in self.nodes:
            if isinstance(node, ast.ImportFrom):
                base = self.base(node)
                for item in node.names if base else ():
                    full = '.'.join((*base, item.name))
                    if self.former_or_now(full.split('.')):
                        found[item.asname or item.name] = full
            elif isinstance(node, ast.Import):
                for item in node.names:
                    if item.asname and self.former_or_now(item.name.split('.')):
                        found[item.asname] = item.name
        return found

    def spelled(self, target, relative):
        """How this file names a module: short inside its own folder, in full from anywhere else."""
        here = self.new_package
        if relative and here:
            common = 0
            while common < min(len(here), len(target)) and here[common] == target[common]:
                common += 1
            up = len(here) - common + 1
            if common and up <= 2 and (common > 1 or len(here) == 1):
                return '.' * up + '.'.join(target[common:])
        return '.'.join(target)

    def import_from(self, node):
        base = self.base(node)
        if base is None or self.published and not node.level and self.known_outside(base, node):
            return
        groups = defaultdict(list)
        split, changed = False, self.path != self.target
        for item in node.names:
            name, bound = item.name, item.asname
            full = [*base, name]
            place = self.names.resolve(full)
            changed = changed or bool(place) or base[:1] == ['tests'] and not node.level and node.module.split('.') != base
            if '.'.join(full) in self.names.moved and place:  # the name is a module itself
                *folder, last = place
                # "x as x" marks a deliberate re-export and stays one.
                same = (bound or name) == last and bound != name
                groups[tuple(folder)].append(item_text(last, None if same else bound or name))
                split = split or last != name or len(node.names) > 1
            else:
                new = place[:-1] if place else base
                groups[tuple(new)].append(item_text(name, bound))
        if not changed:
            return
        relative = bool(node.level)
        start, end = self.s.span(node)
        text = self.s.text[start:end]
        if not split and len(groups) == 1:
            # Only the module part changes. Names, brackets and comments stay.
            match = re.match(r'from\s*([.\w\s\\]+?)\s*(?=\bimport\b)', text)
            target, = groups
            module = self.spelled(target, relative)
            self.s.replace(start + match.start(1), start + match.end(1), module)
            self.realign(node, len(module) - len(match[1]))
            return
        line = self.s.lines[node.lineno - 1]
        before = self.s.text[self.s.starts[node.lineno - 1]:start]
        after = self.s.text[end:self.s.starts[node.end_lineno] - 1]
        alone = not before.strip() and (not after.strip() or after.lstrip().startswith('#')) and not self.inline
        indent = line[:len(line) - len(line.lstrip())] if alone else ''
        noqa = after.rstrip() if alone and 'noqa' in after else ''
        inner = re.findall(r'#[^\n]*', text)
        statements = [statement(self.spelled(target, relative), items, indent, alone) for target, items in groups.items()]
        joined = (noqa + '\n' + indent).join(statements) if alone else '; '.join(statements)
        if inner:
            joined = ('\n' + indent).join([*inner, joined])
        self.s.replace(start, end, joined)

    def known_outside(self, base, node):
        return self.names.published('.'.join(base)) or all(
            self.names.published('.'.join((*base, item.name))) for item in node.names)

    def realign(self, node, shift):
        """Keep names that were lined up under the opening bracket lined up."""
        if not shift or node.end_lineno == node.lineno:
            return
        column = self.s.lines[node.lineno - 1].find('(') + 1
        for number in range(node.lineno + 1, node.end_lineno + 1):
            line = self.s.lines[number - 1]
            if column and len(line) - len(line.lstrip()) == column:
                start = self.s.starts[number - 1]
                self.s.replace(start, start + column, ' ' * (column + shift))

    def import_plain(self, node):
        for item in node.names:
            parts = item.name.split('.')
            start = self.s.offset(item.lineno, item.col_offset)
            if parts[0] in ROOTS and len(parts) > 1:
                new = self.names.resolve(parts)
                if new:
                    self.s.replace(start, start + len(item.name), '.'.join(new))
            elif self.path and self.path.startswith('tests/') and len(parts) == 1:
                new = self.names.resolve(['tests', *parts]) if '.'.join(('tests', *parts)) in self.names.moved else None
                if new:
                    if len(node.names) > 1:
                        raise LayoutError(f'{self.label(node)}: write one import per line')
                    self.s.replace(*self.s.span(node), f'from {".".join(new[:-1])} import {item_text(new[-1], item.asname)}')

    def chain(self, node):
        """``proxy_workbench.vpn_core.X`` after a plain import."""
        if isinstance(self.parents.get(node), ast.Attribute):
            return
        nodes = []
        while isinstance(node, ast.Attribute):
            nodes.append(node)
            node = node.value
        if not (isinstance(node, ast.Name) and node.id in ROOTS and node.id not in self.assigned):
            return
        nodes.reverse()
        parts = [node.id, *(item.attr for item in nodes)]
        for size in range(len(parts), 1, -1):
            new = self.names.moved.get('.'.join(parts[:size]))
            if new:
                if self.names.resolve(parts):
                    self.s.replace(self.s.span(node)[0], self.s.span(nodes[size - 2])[1], new)
                return

    def channel(self, node):
        """A log channel is an interface of its own, except when it is the module's name."""
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, 'id', '')
        if name in LOGGERS and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            value = node.args[0].value
            if value.split('.')[0] in ROOTS and value not in self.r.channels:
                self.s.edits[self.s.span(node.args[0])] = self.s.text[slice(*self.s.span(node.args[0]))]

    def dynamic(self, node):
        """``import_module('.formats', __package__)`` and patches through a module object."""
        name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, 'id', '')
        if name != 'import_module' or not node.args or self.package is None:
            return
        first = node.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str) and first.value.startswith('.'):
            level = len(first.value) - len(first.value.lstrip('.'))
            base = [*self.package[:len(self.package) - level + 1], *first.value[level:].split('.')]
            new = self.names.resolve(base) or base
            self.s.replace(*self.s.span(first), repr(self.spelled(new, True)))
        elif isinstance(first, ast.JoinedStr) and self.path != self.target and not self.helper(node, first):
            self.r.left.append(f'{self.label(node)}: a module name is built from parts')

    def helper(self, node, name):
        """``def _use(name): return import_module(f'.{name}', __package__)``: its callers name the module."""
        owner = node
        while owner is not None and not isinstance(owner, ast.FunctionDef):
            owner = self.parents.get(owner)
        if owner is None or len(name.values) != 2 or constant(name.values[0]) != '.' or not isinstance(name.values[1], ast.FormattedValue):
            return False
        for call in self.nodes:
            if isinstance(call, ast.Call) and getattr(call.func, 'id', '') == owner.name:
                word = constant(call.args[0]) if call.args else None
                new = self.names.resolve([*self.package, *word.split('.')]) if word else None
                spelled = self.spelled(new, True) if new else '.' + (word or '')
                if not word or not spelled.startswith('.'):
                    return False
                self.s.replace(*self.s.span(call.args[0]), repr(spelled[1:]))
        return True

    def listing(self, node):
        """``folder.glob('*.java')`` of a folder whose files went one level down."""
        if (isinstance(node.func, ast.Attribute) and node.func.attr == 'glob' and node.args and constant(node.args[0])
                and '/' not in node.args[0].value and self.where(node.func.value) in self.names.emptied):
            _, end = self.s.span(node.func)
            self.s.replace(end - len('glob'), end, 'rglob')
            outer = self.parents.get(node)
            if isinstance(outer, ast.Call) and getattr(outer.func, 'id', '') == 'sorted' and not outer.keywords:
                _, last = self.s.span(node)  # the order of the names, as before
                self.s.replace(last, last, ', key=lambda path: path.name')

    # places on disk -------------------------------------------------------

    def where(self, node, depth=0):
        """The path in the repository that an expression names before the move, or None."""
        if depth > 12:
            return None
        depth += 1
        if isinstance(node, ast.Attribute) and getattr(node.value, 'id', '') in ('self', 'cls') and len(self.assigned[node.attr]) == 1:
            return self.where(self.assigned[node.attr][0], depth)  # a folder that a test class names for all its tests
        if isinstance(node, ast.Name):
            if len(self.assigned[node.id]) == 1:
                return self.where(self.assigned[node.id][0], depth)
            return PACKAGE if node.id == 'PACKAGE' and not self.assigned[node.id] else None
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            left, right = self.where(node.left, depth), constant(node.right)
            if left is None and right is not None:
                # "folder / 'proxy_workbench' / 'x.py'": a copy of the tree somewhere else has the same places.
                parts = right.split('/')
                left = next(('' for part in parts if part in ROOTS), None)
                right = '/'.join(parts[next((n for n, part in enumerate(parts) if part in ROOTS), 0):])
            return None if left is None or right is None else join(left, right)
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) and node.value.attr == 'parents':
            inner, number = self.where(node.value.value, depth), getattr(node.slice, 'value', None)
            return up(inner, number + 1) if inner is not None and type(number) is int else None
        if isinstance(node, ast.Attribute) and node.attr == 'parent':
            inner = self.where(node.value, depth)
            return None if inner is None else up(inner, 1)
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in ('Path', 'str') and len(node.args) == 1:
                return self.module_file(node.args[0]) or (self.where(node.args[0], depth) if node.func.id == 'str' else None)
            if isinstance(node.func, ast.Attribute):
                inner = self.where(node.func.value, depth)
                if inner is None:
                    return None
                if node.func.attr in ('resolve', 'absolute'):
                    return inner
                words = [constant(item) for item in node.args]
                if node.func.attr == 'joinpath' and all(words):
                    return join(inner, *words)
                if node.func.attr == 'with_name' and len(words) == 1 and words[0]:
                    return join(up(inner, 1), words[0])
        return None

    def module_file(self, node):
        """The present path of ``__file__`` or ``module.__file__``."""
        if isinstance(node, ast.Name) and node.id == '__file__':
            return self.path
        if isinstance(node, ast.Attribute) and node.attr == '__file__':
            name = self.modules.get(node.value.id) if isinstance(node.value, ast.Name) else None
            if name is None:
                return None
            path = name.replace('.', '/')
            for option in (f'{path}.py', f'{path}/__init__.py'):
                if option in self.names.files:
                    return option
            return None
        return None

    def anchor(self, node):
        """The ``Path(__file__)`` or ``Path(module.__file__)`` at the start of an expression, with resolve()."""
        while True:
            outer = self.parents.get(node)
            if isinstance(outer, ast.Attribute) and outer.attr in ('resolve', 'absolute') and isinstance(self.parents.get(outer), ast.Call):
                node = self.parents[outer]
            else:
                return node

    def location(self, node):
        """Expressions that lead from the file itself, and those that lead to a file that moves."""
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'Path' and len(node.args) == 1:
            path = self.module_file(node.args[0])
            new = self.names.moves.get(path) if path else None
            if new:
                self.climb(self.anchor(node), path, new)
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            outer = self.parents.get(node)
            if isinstance(outer, ast.BinOp) and isinstance(outer.op, ast.Div) and outer.left is node and constant(outer.right):
                return  # a longer expression ends elsewhere
            self.joined(node)

    def climb(self, node, path, new):
        """Keep ``parents[1]`` and its relatives on the same folder."""
        deeper = new.count('/') - path.count('/')
        _, start = self.s.span(node)
        steps, last = 0, node
        while isinstance(self.parents.get(last), ast.Attribute) and self.parents[last].attr == 'parent':
            last = self.parents[last]
            steps += 1
        outer = self.parents.get(last)
        if steps:
            if deeper:
                self.s.replace(start, self.s.span(last)[1], climbing(steps + deeper))
            return
        if not isinstance(outer, ast.Attribute):
            return
        use = self.parents[outer]
        if outer.attr == 'parents':
            number = getattr(use.slice, 'value', None) if isinstance(use, ast.Subscript) else None
            if type(number) is not int:
                raise LayoutError(f'{self.label(node)}: parents[] needs a number')
            if deeper:
                self.s.replace(start, self.s.span(use)[1], climbing(number + 1 + deeper))
        elif outer.attr == 'with_name' and isinstance(use, ast.Call):
            word = constant(use.args[0])
            old = join(up(path, 1), word) if word else None
            wanted = self.names.file(old) or old if old else None
            if wanted and up(wanted, 1) == up(new, 1):
                self.s.replace(*self.s.span(use.args[0]), repr(PurePosixPath(wanted).name))
            elif deeper:
                self.s.replace(start, self.s.span(outer)[1], climbing(1 + deeper) + '.joinpath')
                if wanted and wanted != old:
                    self.s.replace(*self.s.span(use.args[0]), repr(below(wanted, up(path, 1))))

    def joined(self, node):
        """``ROOT / 'proxy_workbench' / 'x.py'``, also through a local name."""
        path = self.where(node)
        new = self.names.file(path) if path else None
        if not new or self.s.kept(node.lineno, node.end_lineno):
            return
        words = []
        while isinstance(node, ast.BinOp) and constant(node.right):
            words.insert(0, node.right)
            node = node.left
        folder = self.where(node)
        if folder is None:  # the words themselves begin with the folder that is known
            folder = ''
            while words[0].value.split('/')[-1] not in ROOTS and len(words) > 1 and words[0].value.split('/')[0] not in ROOTS:
                words.pop(0)
            lead = words[0].value[:words[0].value.index(path.split('/')[0])]
            if lead:
                new = lead + new
        if folder and not new.startswith(folder + '/'):
            self.r.left.append(f'{self.label(node)}: {path} is now {new}')
            return
        # Leave the leading words alone that both paths share.
        while len(words) > 1 and new.startswith(join(folder, words[0].value) + '/'):
            folder = join(folder, words.pop(0).value)
        self.s.replace(self.s.span(words[0])[0], self.s.span(words[-1])[1], repr(below(new, folder)))

    def name_list(self, node):
        """``f'proxy_workbench/{name}.py' for name in ('x', 'y')``, as a loop or a comprehension."""
        sources = [(node.target, node.iter)] if isinstance(node, ast.For) else [
            (item.target, item.iter) for item in node.generators]
        for target, items in sources:
            named = None
            if isinstance(items, ast.Name):  # names = ('x', 'y') above its only loop
                named, values = items.id, self.assigned[items.id]
                items = values[0] if len(values) == 1 else None
            if not (isinstance(target, ast.Name) and isinstance(items, (ast.Tuple, ast.List, ast.Set))):
                continue
            kinds = set()
            for text in ast.walk(node):
                if not isinstance(text, ast.JoinedStr):
                    continue
                for index, part in enumerate(text.values):
                    if isinstance(part, ast.FormattedValue) and getattr(part.value, 'id', '') == target.id and index:
                        before = constant(text.values[index - 1]) or ''
                        after = (constant(text.values[index + 1]) if index + 1 < len(text.values) else '') or ''
                        lead = re.search(rf'(?:{_ROOT})(?:[./]{_NAME})*[./]$', before)
                        if lead:
                            kinds.add((lead[0], after.startswith('.py') and '/' in lead[0]))
            words = [item for item in items.elts if isinstance(item, ast.Constant) and isinstance(item.value, str)]
            moved = {}
            for lead, ending in kinds:
                for item in words:
                    old = (lead + item.value).replace('.', '/') if lead.endswith('.') else lead + item.value
                    old = old if old.endswith('.py') else old + '.py'
                    new = self.names.file(old)
                    if new and new.startswith(lead.replace('.', '/')):
                        short = new[len(lead):]
                        if lead.endswith('.'):
                            short = short.removesuffix('.py').replace('/', '.')
                        elif not item.value.endswith('.py'):
                            short = short.removesuffix('.py')
                        moved.setdefault(item, set()).add(short)
            if not moved:
                continue
            if len(kinds) > 1 or named and self.uses[named] > 2:
                self.r.left.append(f'{self.label(items)}: names used in two ways: '
                                   + ', '.join(item.value for item in moved))
                continue
            for item, (short, *_) in moved.items():
                if not self.s.kept(item.lineno):
                    self.s.replace(*self.s.span(item), repr(short))

    # strings and comments -------------------------------------------------

    def tokens(self):
        if self.inline:
            return
        done = sorted(self.s.edits)
        before = ('', '')
        for item in tokenize.generate_tokens(io.StringIO(self.s.text).readline):
            comment = item.type == tokenize.COMMENT
            command = before[1] == ',' and before[0][1:-1] == '-m'
            if not comment and item.type != tokenize.NL:
                before = before[1], item.string
            if not comment and item.type != token.STRING and item.type != getattr(token, 'FSTRING_MIDDLE', -1):
                continue
            if self.s.kept(item.start[0], item.end[0]):
                continue
            start = self.s.starts[item.start[0] - 1] + item.start[1]
            end = self.s.starts[item.end[0] - 1] + item.end[1]
            raw = self.s.text[start:end]  # not item.string: it drops one of two braces
            near = bisect(done, (end,))
            if near and done[near - 1][1] > start:
                continue
            line = self.s.lines[item.start[0] - 1]
            if comment or (item.start[0], len(line[:item.start[1]].encode('utf-8'))) in self.docstrings:
                new = self.r.prose(raw)
            else:
                new = MENTION.sub(lambda match, command=command: self.r.mention(
                    match, raw, published=self.published, command=command), raw)
            self.s.replace(start, end, new)


def constant(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def join(folder, *words):
    parts = [part for part in folder.split('/') if part]
    for part in '/'.join(words).split('/'):
        if part == '..':
            parts = parts[:-1]
        elif part not in ('', '.'):
            parts.append(part)
    return '/'.join(parts)


def up(path, steps):
    parts = [part for part in path.split('/') if part]
    return None if steps > len(parts) else '/'.join(parts[:len(parts) - steps])


def below(path, folder):
    return path.removeprefix(folder + '/') if folder else path


def climbing(steps):
    return '.parent' if steps == 1 else f'.parents[{steps - 1}]'


def item_text(name, bound):
    return name if bound is None else f'{name} as {bound}'


def statement(module, items, indent, wrap):
    line = f'from {module} import {", ".join(items)}'
    if not wrap or len(indent) + len(line) <= WIDTH:
        return line
    rows, row = [], ''
    for item in items:
        if row and len(indent) + 4 + len(row) + len(item) + 2 > WIDTH:
            rows.append(row.rstrip())
            row = ''
        row += item + ', '
    rows.append(row.rstrip())
    inside = f'\n{indent}    '
    return f'from {module} import ({inside}{inside.join(rows)}\n{indent})'
