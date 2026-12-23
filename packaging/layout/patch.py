"""Carry a patch from before the folders over to the present tree.

    gh pr diff 189 | python packaging/layout/patch.py | git apply --3way
    git diff main...my-branch | python packaging/layout/patch.py | git apply --3way
    python packaging/layout/move.py

Only the paths of the patch change here. Git then merges its text with the moved file, because the
``index`` lines still name the old contents. ``move.py`` sorts new files and corrects former names.
"""
from __future__ import annotations

from pathlib import Path
import re
import sys

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import android  # noqa: E402
from names import PACKAGE, load  # noqa: E402
from places import Places  # noqa: E402


def present(path, moved, places):
    """Where a file of the old tree is now, or where a new one belongs."""
    if path in moved:
        return moved[path]
    name = re.fullmatch(rf'{PACKAGE}/((?:unblock/)?\w+)\.py', path)
    if name and name[1] not in places.data['package']['root']:
        place = places.module(name[1])
        return f'{PACKAGE}/{place}.py' if place else path
    name = re.fullmatch(rf'{android.APP}/src/(\w+)\.java', path)
    if name:
        folder = android.place(places.data['android'], name[1])
        return path if folder is None else f"{android.APP}/src/{folder.replace('.', '/')}/{name[1]}.java".replace('//', '/')
    return path


def translate(text, moved, places):
    """The patch with present paths in its headers."""
    result, inside = [], False
    for line in text.splitlines(keepends=True):
        head = re.match(r'diff --git a/(\S+) b/(\S+)$', line)
        if head:
            inside = True
            line = f'diff --git a/{present(head[1], moved, places)} b/{present(head[2], moved, places)}\n'
        elif line.startswith('@@'):
            inside = False
        elif inside:
            line = re.sub(r'^(--- a/|\+\+\+ b/|rename from |rename to |copy from |copy to )(\S+)',
                          lambda match: match[1] + present(match[2], moved, places), line)
        result.append(line)
    return ''.join(result)


def main():
    if sys.stdin.isatty():
        print(__doc__)
        return 2
    text = sys.stdin.buffer.read().decode('utf-8', 'surrogateescape')
    moved = load(HERE / 'moved.json')
    sys.stdout.buffer.write(translate(text, moved, Places(HERE / 'layout.json')).encode('utf-8', 'surrogateescape'))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
