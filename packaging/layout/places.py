"""Where every file goes: exceptions by name first, then rules. A file that no rule knows is an error.

``layout.json`` holds both. A module of the package has its line there, or a rule for its prefix. A test
goes to the folder of the module it is about, which its name and its imports say.
"""
from __future__ import annotations

import ast
from collections import Counter
from pathlib import PurePosixPath
import re

from names import PACKAGE, LayoutError, load

UNKNOWN = """{path}: no rule knows where this file belongs.
  Add it to one folder in packaging/layout/layout.json:  "{key}": "{key}"
  or move it into the right folder of {root}/ by hand. docs/architecture.md says what belongs where."""


class Places:
    def __init__(self, path):
        self.data = load(path)
        self.folders = self.data['package']['folders']
        self.exact = {}
        for folder, entry in self.folders.items():
            for old, new in entry['modules'].items():
                if old in self.exact:
                    raise LayoutError(f'layout.json: {old} is listed twice')
                self.exact[old] = f'{folder}/{new}'
        self.rules = sorted(self.data['package']['rules'], key=lambda rule: -len(rule['prefix']))

    # the package ----------------------------------------------------------

    def loose(self, files):
        """Python files that lie in a folder of the old layout: the root of the package and ``unblock``."""
        fixed = set(self.data['package']['root'])
        for path in sorted(files):
            if path.startswith(PACKAGE + '/') and path.endswith('.py'):
                name = path.removeprefix(PACKAGE + '/').removesuffix('.py')
                folder, _, last = name.rpartition('/')
                if folder in self.data['package']['old'] and name not in fixed and last != '__init__':
                    yield path, name

    def module(self, name):
        if name in self.exact:
            return self.exact[name]
        for rule in self.rules:
            if name.startswith(rule['prefix']):
                short = name.removeprefix(rule['strip'])
                if short.isidentifier():
                    return f"{rule['folder']}/{short}"
        return None

    def package(self, files, earlier):
        moves, missing = {}, []
        taken = {path for path in files if path.startswith(PACKAGE + '/')}
        for path, name in self.loose(files):
            if path in earlier:
                if name in self.data['package']['anchors']:
                    continue  # a launcher that an earlier run left in place of the module
                raise LayoutError(f'{path} is back, its code already lives in {earlier[path]}: merge the two by hand')
            place = self.module(name)
            if place is None:
                missing.append(UNKNOWN.format(path=path, key=name, root=PACKAGE))
                continue
            new = f'{PACKAGE}/{place}.py'
            if new in taken or new in moves.values():
                missing.append(f'{path}: {new} is already used, give it another name in layout.json')
                continue
            moves[path] = new
        return moves, missing

    # tests ----------------------------------------------------------------

    def tests(self, files, moves, read):
        """``read`` gives the text of a path. Helpers go to tests/support."""
        rules = self.data['tests']
        loose = sorted(path for path in files if re.fullmatch(r'tests/[^/]+\.py', path) and path != 'tests/__init__.py')
        folder_of = {}
        for path in files | set(moves):
            if path.startswith(PACKAGE + '/') and path.endswith('.py'):
                new = moves.get(path, path)
                folder = new.removeprefix(PACKAGE + '/').rpartition('/')[0]
                if folder:
                    name = path.removeprefix(PACKAGE + '/').removesuffix('.py').replace('/', '.')
                    folder_of[name] = folder
                    folder_of.setdefault(new.removeprefix(PACKAGE + '/').removesuffix('.py').replace('/', '.'), folder)
        places, waiting, missing = {}, {}, []
        for path in loose:
            name = PurePosixPath(path).stem
            if name in rules['files']:
                places[path] = rules['files'][name]
            elif not name.startswith('test_'):
                places[path] = 'support'
            else:
                about = self.about(name, read(path), folder_of, rules)
                if isinstance(about, str):
                    places[path] = about
                else:
                    waiting[path] = about
        # A test that only builds on other tests goes to them.
        while waiting:
            settled = {}
            for path, others in waiting.items():
                votes = Counter(places[other] for other in others if other in places and places[other] != 'support')
                if votes:
                    settled[path] = min(votes, key=lambda folder: (-votes[folder], folder))
            if not settled:
                missing += [UNKNOWN.format(path=path, key=PurePosixPath(path).stem, root='tests') for path in waiting]
                break
            places.update(settled)
            waiting = {path: others for path, others in waiting.items() if path not in settled}
        # A folder for a single test says nothing.
        present = Counter(path.removeprefix('tests/').rpartition('/')[0] for path in files if path.startswith('tests/'))
        for _ in range(3):
            sizes = Counter(places.values()) + present
            for path, folder in places.items():
                if sizes[folder] == 1 and '/' in folder:
                    places[path] = folder.rpartition('/')[0]
        return {path: f'tests/{folder}/{PurePosixPath(path).name}' for path, folder in places.items()}, missing

    def about(self, name, text, folder_of, rules):
        """The folder a test belongs to, or the other tests it builds on."""
        stem = name.removeprefix('test_')
        for rule in rules['names']:
            if re.search(rule['match'], stem):
                return rule['folder']
        used, others = Counter(), set()
        tree = ast.parse(text)
        bound = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and not node.level and node.module:
                parts = node.module.split('.')
                for item in node.names:
                    if parts[0] == PACKAGE:
                        full = '.'.join([*parts[1:], item.name])
                        module = full if full in folder_of else '.'.join(parts[1:])
                        if module in folder_of:
                            used[module] += 1
                            bound[item.asname or item.name] = module
                    elif parts[0] == 'tests':
                        other = parts[1] if len(parts) > 1 else item.name
                        others.add(f'tests/{other}.py')
            elif isinstance(node, ast.Name) and node.id in bound:
                used[bound[node.id]] += 1
        for match in re.finditer(rf'{PACKAGE}[./]([a-z_]\w*(?:[./][a-z_]\w*)?)', text):
            for option in (match[1].replace('/', '.'), re.split(r'[./]', match[1])[0]):
                if option in folder_of:
                    used[option] += 1
                    break
        # The name of the test beats everything: test_vpn_core_restart is about vpn_core.
        plain = re.sub(r'\d+$', '', stem)
        for module in sorted(used, key=lambda module: (-len(module), module)):
            short = module.replace('.', '_')
            if plain == short or plain.startswith(short + '_') and len(short) > 3:
                return folder_of[module]
        votes = Counter()
        for module, count in used.items():
            votes[folder_of[module]] += min(count, 12)
        helpers = set(rules['helpers'])
        if set(votes) - helpers:
            votes = Counter({folder: count for folder, count in votes.items() if folder not in helpers})
        if votes:
            order = list(self.folders)
            return max(votes, key=lambda folder: (votes[folder], -order.index(folder) if folder in order else 0))
        for rule in rules['texts']:
            if re.search(rule['match'], text):
                return rule['folder']
        return others

    # limits ---------------------------------------------------------------

    def sizes(self, files):
        """Folders that break the rule of the architecture: one lonely module, or too many."""
        limit = self.data['package']['limit']
        count = Counter(path.removeprefix(PACKAGE + '/').rpartition('/')[0] for path in files
                        if path.startswith(PACKAGE + '/') and path.endswith('.py') and not path.endswith('__init__.py'))
        return [f'{PACKAGE}/{folder}: {number} modules' for folder, number in sorted(count.items())
                if folder and (number < 2 or number > limit)]
