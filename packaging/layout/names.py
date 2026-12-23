"""Which name every moved file had and has: the one table that all rewriting asks."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
import json
from pathlib import Path, PurePosixPath

#: Folders whose Python files are imported by a dotted name from the root of the repository.
ROOTS = ('proxy_workbench', 'tests')
PACKAGE = 'proxy_workbench'


class LayoutError(Exception):
    """The tree or the map needs a decision by a person."""


def dotted(path):
    """``tests/vpn/test_x.py`` -> ``tests.vpn.test_x``. A folder stays ``proxy_workbench.vpn.__init__``."""
    return path.removesuffix('.py').replace('/', '.')


def is_module(path):
    return path.endswith('.py') and path.split('/')[0] in ROOTS and not path.startswith('tests/fixtures/')


@dataclass
class Names:
    """Paths and dotted names before and after, for the whole repository."""

    files: set                                      # every tracked path before this run
    moves: dict                                     # old path -> new path, this run
    earlier: dict = field(default_factory=dict)     # the same of all earlier runs
    public: set = field(default_factory=set)        # former dotted names that people type or import
    classes: dict = field(default_factory=dict)     # full names of Java classes

    def __post_init__(self):
        self.first = not self.earlier
        self.moved_files = {**self.earlier, **self.moves}
        self.moved = {dotted(old): dotted(new) for old, new in self.moved_files.items() if is_module(old)}
        self.was = {new: old for old, new in self.moved.items()}
        self.before = _modules(self.files)
        self.after = _modules((self.files - self.moves.keys()) | set(self.moves.values()))
        # A bare "vpn_core.py" in prose names one file only when no other file of the repository has that name.
        rest = {PurePosixPath(path).name for path in self.files - self.moves.keys()}
        places = defaultdict(set)
        for old, new in self.moved_files.items():
            if is_module(old) and old.startswith(PACKAGE + '/'):
                places[PurePosixPath(old).name].add(new)
        self.bare = {name: next(iter(found)).removeprefix(PACKAGE + '/') for name, found in places.items()
                     if len(found) == 1 and name not in rest}
        #: Folders whose files went into folders below them.
        self.emptied = {old.rpartition('/')[0] for old, new in self.moves.items()
                        if new.startswith(old.rpartition('/')[0] + '/')} - {'tests'}
        self.starts = {path.split('/')[0] for path in self.moved_files}

    def resolve(self, parts):
        """Current dotted parts for former ones, or None when nothing changes."""
        for size in range(len(parts), 1, -1):
            name = '.'.join(parts[:size])
            if name in self.moved:
                return [*self.moved[name].split('.'), *parts[size:]]
            if not self.first and name in self.after:
                return None  # already the current name
        return None

    def file(self, path):
        """The current path of a former one, or None when it did not move."""
        new = self.moved_files.get(path)
        return None if new is None or new == path else new

    def suffix(self, path):
        """The same for a path that something stands in front of: ``Lib/proxy_workbench/x.py``."""
        parts = path.split('/')
        for index, part in enumerate(parts):
            if part in self.starts:
                new = self.file('/'.join(parts[index:]))
                if new:
                    return '/'.join([*parts[:index], new])
        return None

    def published(self, name):
        """Is this former module one of those that work under both names?"""
        parts = name.split('.')
        return any('.'.join(parts[:size]) in self.public for size in range(2, len(parts) + 1))


def _modules(files):
    found = set()
    for path in files:
        if is_module(path):
            name = dotted(path)
            found.add(name.removesuffix('.__init__'))
            parts = name.split('.')
            found.update('.'.join(parts[:size]) for size in range(1, len(parts)))
    return found


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8')) if Path(path).is_file() else {}
