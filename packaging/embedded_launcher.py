"""Portable entry point for the Windows embeddable distribution."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import stat
import sys


def _verify(root):
    # Derive paths from actual files. Never open a path taken from JSON.
    manifest = 'portable-sha256.json'
    pending = [root]
    actual = {}
    recorded = None
    while pending:
        for path in pending.pop().iterdir():
            name = path.relative_to(root).as_posix()
            if name in ('data', 'cache', 'logs'):
                continue  # inspected separately by portable_profile
            info = path.lstat()
            if getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError
            if stat.S_ISDIR(info.st_mode):
                # The standard -m worker can write bytecode in Lib.
                if path.name != '__pycache__' or not name.startswith('Lib/'):
                    pending.append(path)
                continue
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError
            if name == manifest:
                if info.st_size > 8 << 20:
                    raise ValueError
                recorded = json.loads(path.read_bytes())
            else:
                with path.open('rb') as stream:
                    actual[name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    required = {'python.exe', 'pythonw.exe', 'proxy-workbench-portable.json',
                'Lib/proxy_workbench/__main__.py', 'Lib/proxy_workbench/desktop/updates/portable_profile.py'}
    if not required <= actual.keys() or actual != recorded:
        raise ValueError


def main():
    root = Path(__file__).resolve().parent
    try:
        if root != Path(sys.executable).resolve().parent:
            raise ValueError
        _verify(root)
    except (OSError, ValueError, RecursionError):
        message = ('Cannot verify Proxy Workbench. Check the original ZIP digest and '
                   'extract it to a new private NTFS directory.')
        if sys.stderr is not None:
            print(message, file=sys.stderr)
        elif sys.platform == 'win32':
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, message, 'Proxy Workbench', 0x10)
        return 2

    from proxy_workbench.desktop.updates.portable_profile import prepare_windows
    result = prepare_windows(sys.argv[1:])
    if result is not None:
        return result
    from proxy_workbench.desktop.host import resolve_layout
    layout = resolve_layout()
    if not layout.portable or layout.root != root:
        return 2
    # The normal --portable command would rewrite the sealed marker.
    if sys.argv[1:2] == ['--portable']:
        return 0
    from proxy_workbench.__main__ import main as route
    return route()


if __name__ == '__main__':
    raise SystemExit(main())
