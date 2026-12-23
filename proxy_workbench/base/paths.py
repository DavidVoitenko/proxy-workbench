"""Where the application keeps its data and how it starts its own worker processes."""
from __future__ import annotations

import ntpath
import os
import re
from pathlib import Path
import stat
import sys

PACKAGE = Path(__file__).resolve().parents[1]
FROZEN = bool(getattr(sys, 'frozen', False))

# Read before either the browser host or a vault backend can be imported.
VIEWS_FILE = 'gui-views.json'
PRIVATE_DB = 'personal.sqlite3'
PRIVATE_VAULT = 'personal.pwv'


def default_data(environ=None):
    """Use the same writable data folder for the CLI, GUI and desktop host."""
    # Lazy import: desktop uses PACKAGE, while command parsers call this helper.
    from proxy_workbench.desktop.host import resolve_layout
    return resolve_layout(environ=environ, frozen_=FROZEN, package=PACKAGE).data


def worker_command(*args):
    """Command line that runs the CLI in a child process, frozen or not."""
    if FROZEN:
        return [sys.executable, *args]
    return [sys.executable, '-u', '-m', 'proxy_workbench', *args]


def windows_local_path(path):
    """Validate a local drive path without loading Windows storage or network code."""
    if not path.is_absolute() or not re.fullmatch('[a-zA-Z]:', path.drive):
        return False
    for part in path.parts[1:]:
        if (part.endswith((' ', '.')) or re.search(r'[:*?"<>|\x00-\x1f]', part)
                or (ntpath.isreserved(part) if hasattr(ntpath, 'isreserved')
                    else type(path)(part).is_reserved())):
            return False
    return True


def snapshot_time_ns(info: os.stat_result) -> int:
    """Timestamp comparable across lstat(path) and fstat(handle) of the same file.

    Windows can return creation time for a path's ctime and metadata change
    time for the open handle. Use the explicit creation field there (3.12+).
    On 3.11 Windows both calls already use creation time. Keep POSIX ctime,
    including metadata-only changes, and always check identity, size and mtime
    separately. For two handle-only samples retain their real change times.
    """
    if os.name == 'nt' and hasattr(info, 'st_birthtime_ns'):
        return info.st_birthtime_ns
    return info.st_ctime_ns


def regular_file(info: os.stat_result) -> bool:
    """Some Windows reparse points have the mode of an ordinary file."""
    return stat.S_ISREG(info.st_mode) and not (
        getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def unchanged_read(before, opened, closing, after) -> bool:
    """Check path and handle pairs without mixing Windows ctime meanings."""
    if before.st_ctime_ns != after.st_ctime_ns or opened.st_ctime_ns != closing.st_ctime_ns:
        return False
    return all(regular_file(info) and os.path.samestat(before, info) and info.st_nlink == before.st_nlink
               and info.st_size == before.st_size and info.st_mtime_ns == before.st_mtime_ns
               and snapshot_time_ns(info) == snapshot_time_ns(before)
               for info in (opened, closing, after))


def closed_write_info(path: Path, made: os.stat_result, sha256: str) -> os.stat_result | None:
    """Accept Windows' delayed last-write time only after checking the closed bytes."""
    import hashlib

    current = path.lstat()
    if (not regular_file(current) or not os.path.samestat(made, current)
            or made.st_nlink != 1 or current.st_nlink != 1 or made.st_size != current.st_size
            or snapshot_time_ns(made) != snapshot_time_ns(current)):
        return None
    if current.st_mtime_ns != made.st_mtime_ns:
        # A concurrent same-length edit can also change the timestamp.
        with path.open('rb') as stream:
            opened = os.fstat(stream.fileno())
            if not regular_file(opened) or not os.path.samestat(current, opened):
                return None
            remaining = made.st_size
            digest = hashlib.sha256()
            while remaining:
                block = stream.read(min(remaining, 256 * 1024))
                if not block:
                    return None
                digest.update(block)
                remaining -= len(block)
            if (stream.read(1) or digest.hexdigest() != sha256
                    or not unchanged_read(current, opened, os.fstat(stream.fileno()), path.lstat())):
                return None
    return current
