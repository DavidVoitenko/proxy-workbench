"""The package's own Python files as they lie on disk.

The rollback fingerprint, the community gallery and the layout tests read the
tree through this module, so a module added to any folder is covered at once.
"""
from __future__ import annotations

import ast
from pathlib import Path
import stat


def modules(package) -> dict[str, Path]:
    """Every ``*.py`` below ``package``, keyed by its POSIX path inside it.

    Installed copies from before the folders existed give their flat names, so
    a fingerprint recorded by an older version is still reproducible.
    """
    package = Path(package)
    found = {}
    pending = [package]
    while pending:
        for path in pending.pop().iterdir():
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                if path.name != '__pycache__':
                    pending.append(path)
            elif path.suffix == '.py':
                if not stat.S_ISREG(info.st_mode):
                    raise ValueError(f'not a regular source file: {path.name}')
                found[path.relative_to(package).as_posix()] = path
    return dict(sorted(found.items()))


def packages(package) -> list[str]:
    """Dotted folders holding an ``__init__.py``: the list setuptools needs."""
    root = Path(package).name
    return [root + ''.join('.' + part for part in Path(name).parent.parts)
            for name in sorted(modules(package), key=lambda name: Path(name).parent.parts)
            if name.rpartition('/')[2] == '__init__.py']


def closure(package, roots) -> list[str]:
    """Files that importing ``roots`` executes, from module-level imports only."""
    package = Path(package).resolve()  # a checkout may be reached through a link
    files = modules(package)
    names = {name.removesuffix('.py').removesuffix('/__init__').replace('/', '.'): name for name in files}
    names[''] = names.pop('__init__')
    folders = {name for name, file in names.items() if file.endswith('__init__.py')}
    pending = [Path(root).resolve().relative_to(package).as_posix() for root in roots]
    needed = set()
    while pending:
        file = pending.pop()
        if file in needed:
            continue
        needed.add(file)
        parents = file.split('/')[:-1]
        pending.extend('/'.join([*parents[:n], '__init__.py']) for n in range(len(parents) + 1))
        for node in _module_level(ast.parse(files[file].read_bytes())):
            if not isinstance(node, ast.ImportFrom):
                continue
            if node.level:
                base = [*parents[:len(parents) - node.level + 1], *(node.module or '').split('.')]
            elif (node.module or '').split('.')[0] == package.name:
                base = node.module.split('.')[1:]
            else:
                continue
            base = '.'.join(part for part in base if part)
            for wanted in (base, *('.'.join(filter(None, (base, item.name))) for item in node.names)):
                if wanted in names and (wanted in folders or wanted == base or base in folders):
                    pending.append(names[wanted])
    return sorted(needed)


def _module_level(tree):
    """Statements that run on import. Function bodies are deliberately skipped."""
    pending = list(tree.body)
    while pending:
        node = pending.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            pending.extend(child for child in ast.iter_child_nodes(node) if isinstance(child, (ast.stmt, ast.excepthandler)))
